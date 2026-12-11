"""
Huey background tasks for media processing.

Tasks run in worker processes/threads, separate from the Flask web server.
Each task that needs database access must create its own Flask application context.
"""
from datetime import datetime, timezone
from typing import Optional
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait
from pathlib import Path
import os
import uuid
import logging

from huey_config import huey
from app.lib.processing import process_single_file
from app.lib.thumbnail import generate_thumbnail
from app.lib.perceptual import detect_perceptual_duplicates
from app.models import Job, File, JobStatus, ConfidenceLevel
from app.lib.tz import resolve_timezone_name, to_utc_naive

logger = logging.getLogger(__name__)

# Processing configuration
BATCH_COMMIT_SIZE = 10  # Commit every N files for database performance
ERROR_THRESHOLD = float(os.environ.get('ERROR_THRESHOLD', 0.10))  # Halt job if >N% failures
MIN_SAMPLE_SIZE = 10    # Need minimum files before checking threshold


def get_app():
    """
    Create Flask application for use in worker context.

    Must be called inside task to avoid import-time side effects.
    """
    from app import create_app

    # Same resolution as run.py, so the worker matches the web process
    config_name = os.environ.get('FLASK_ENV', 'development')
    if config_name not in ('development', 'production'):
        config_name = 'development'
    return create_app(config_name)


THUMBNAIL_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.heic', '.heif', '.mp4', '.mov', '.avi', '.mkv'}

# Job states a queued task is allowed to pick up. Anything else (cancelled,
# paused before the task started, already finished) is left untouched.
STARTABLE_STATES = (JobStatus.PENDING, JobStatus.RUNNING)


def _runner_key(job_id: int) -> str:
    return f'job_{job_id}_runner'


def _claim_job(db, job_id: int) -> str:
    """
    Mark this task as the job's current runner and return its token.

    A paused task may still be winding down when the user resumes and a new
    task starts. The newest task owns the job; older ones notice the token
    changed (see _still_runner) and stop without writing anything further.
    """
    from app.models import Setting

    token = uuid.uuid4().hex
    setting = Setting.query.filter_by(key=_runner_key(job_id)).first()
    if setting:
        setting.value = token
    else:
        db.session.add(Setting(key=_runner_key(job_id), value=token))
    db.session.commit()
    return token


def _still_runner(db, job_id: int, token: str) -> bool:
    """Whether this task is still the job's current runner."""
    from app.models import Setting

    value = db.session.execute(
        db.select(Setting.value).where(Setting.key == _runner_key(job_id))
    ).scalar()
    return value == token


def _release_job(db, job_id: int, token: str):
    """Drop the runner token if it is still ours."""
    from app.models import Setting

    Setting.query.filter_by(key=_runner_key(job_id), value=token).delete()
    db.session.commit()


def _mark_job_failed(db, job_id: int, error: Exception):
    """Record a task-level failure. The session may be unusable, so reset it first."""
    db.session.rollback()
    job = db.session.get(Job, job_id)
    if job is not None:
        job.status = JobStatus.FAILED
        job.error_message = str(error)[:500]  # Truncate long errors
        job.completed_at = datetime.now(timezone.utc)
        db.session.commit()


def _should_halt_job(processed: int, errors: int, threshold: float, min_sample: int) -> bool:
    """
    Check if error rate exceeds threshold.

    Args:
        processed: Number of files processed so far
        errors: Number of errors encountered
        threshold: Maximum acceptable error rate (0.0-1.0)
        min_sample: Minimum files to process before checking threshold

    Returns:
        True if job should halt due to error rate
    """
    if processed < min_sample:
        return False
    return (errors / processed) > threshold


def _commit_pending_updates(db, pending_updates: list):
    """
    Apply pending file updates to database.

    Updates File records with processing results (hashes, metadata, timestamps, thumbnails).
    Uses flush() to write changes without committing transaction.

    Args:
        db: SQLAlchemy database instance
        pending_updates: List of dicts with 'file_id', 'result', and 'thumbnail_path' keys
    """
    for update in pending_updates:
        file_obj = db.session.get(File, update['file_id'])
        result = update['result']

        file_obj.file_hash_sha256 = result['sha256']
        file_obj.file_hash_perceptual = result['perceptual_hash']
        file_obj.file_size_bytes = result['file_size_bytes']
        file_obj.mime_type = result['mime_type']

        # Parse timestamp if present
        if result['detected_timestamp']:
            file_obj.detected_timestamp = to_utc_naive(datetime.fromisoformat(result['detected_timestamp']))

        file_obj.timestamp_source = result['timestamp_source']
        file_obj.confidence = ConfidenceLevel(result['confidence'])
        file_obj.timestamp_candidates = result['timestamp_candidates']
        file_obj.image_width = result.get('image_width')
        file_obj.image_height = result.get('image_height')

        # Set thumbnail path if generated
        if update.get('thumbnail_path'):
            file_obj.thumbnail_path = update['thumbnail_path']

    db.session.flush()  # Flush but don't commit yet


def _mark_duplicate_groups(db, job):
    """
    Detect and mark duplicate groups based on SHA256 hash.

    Files with identical SHA256 hashes are duplicates. Sets exact_group_id
    to the hash value for all files in groups of 2+ identical files.

    Args:
        db: SQLAlchemy database instance
        job: Job object with files to check
    """
    from collections import defaultdict

    # Group files by SHA256 hash
    hash_groups = defaultdict(list)
    for file in job.files:
        if file.file_hash_sha256:
            hash_groups[file.file_hash_sha256].append(file)

    # Mark files that have duplicates (2+ files with same hash)
    duplicate_count = 0
    for hash_value, files in hash_groups.items():
        if len(files) > 1:
            for file in files:
                file.exact_group_id = hash_value
                file.exact_group_confidence = 'high'  # SHA256 matches are always high confidence
                duplicate_count += 1

    if duplicate_count > 0:
        logger.info(f"Job {job.id}: marked {duplicate_count} files in duplicate groups")

    db.session.flush()


@huey.task()
def process_import_job(job_id: int) -> dict:
    """
    Process an import job with multi-threaded file processing.

    Pipeline:
    1. Claim the job (refused if it was cancelled, paused or already finished)
    2. Process unprocessed files in a thread pool, a bounded number at a time
    3. Record results, track progress, enforce the error threshold
    4. On pause/cancel/halt: stop handing out files, record what is in flight, return
    5. Detect duplicates and mark the job COMPLETED

    Not retried automatically: a failed job stays FAILED until the user acts.

    Returns:
        Dict with 'job_id', 'status', 'processed' and, when relevant, 'errors'
    """
    app = get_app()

    with app.app_context():
        from app import db

        job = db.session.get(Job, job_id)
        if job is None:
            logger.error(f"Job {job_id} not found")
            return {'error': f'Job {job_id} not found'}

        if job.status not in STARTABLE_STATES:
            logger.info(f"Job {job_id} is {job.status.value}; not starting")
            return {'job_id': job_id, 'status': job.status.value, 'processed': job.progress_current}

        token = _claim_job(db, job_id)

        # Check if this is a resume (job already has started_at)
        is_resume = job.started_at is not None

        job.status = JobStatus.RUNNING
        if not is_resume:
            job.started_at = datetime.now(timezone.utc)
        db.session.commit()

        try:
            # Get all files sorted alphabetically (user decision from CONTEXT.md)
            all_files = sorted(job.files, key=lambda f: f.original_filename)
            job.progress_total = len(all_files)

            # A file is done once it has a hash (success) or an error (failed).
            # Failed files are not retried on resume, so errors are counted once.
            files = [
                f for f in all_files
                if f.file_hash_sha256 is None and f.processing_error is None
            ]
            error_count = sum(1 for f in all_files if f.processing_error is not None)
            processed_count = len(all_files) - len(files)

            job.progress_current = processed_count
            job.error_count = error_count
            db.session.commit()

            if processed_count > 0:
                logger.info(f"Job {job_id} RESUME: {processed_count}/{len(all_files)} done, {len(files)} remaining")
            else:
                logger.info(f"Job {job_id} START: {len(all_files)} files to process")

            # Get processing configuration
            max_workers = app.config.get('WORKER_THREADS') or os.cpu_count() or 1
            min_year = app.config.get('MIN_VALID_YEAR', 2000)
            default_tz = resolve_timezone_name(app)

            # Get thumbnails directory
            thumbnails_dir = app.config.get('THUMBNAILS_FOLDER')
            if not thumbnails_dir:
                thumbnails_dir = Path(app.config['UPLOAD_FOLDER']).parent / 'thumbnails'
                thumbnails_dir.mkdir(parents=True, exist_ok=True)

            logger.info(f"Processing {len(files)} files with {max_workers} workers")

            pending_updates = []  # Batch updates for performance
            # Plain values, so worker threads never touch ORM objects
            queue = [(f.id, f.storage_path, f.original_filename) for f in files]
            files_by_id = {f.id: f for f in files}
            next_index = 0
            in_flight = {}  # future -> file id
            stop_status = None  # 'paused' / 'cancelled' / 'halted' / 'superseded'

            def record(future):
                """Apply one finished file's result. Returns True if the job must halt."""
                nonlocal processed_count, error_count
                file_obj = files_by_id[in_flight.pop(future)]
                result = future.result()
                processed_count += 1

                job.progress_current = processed_count
                job.current_filename = file_obj.original_filename

                if result['status'] == 'error':
                    error_count += 1
                    job.error_count = error_count
                    file_obj.processing_error = result.get('error') or 'Unknown error'
                    logger.error(
                        f"File processing error [{error_count}/{processed_count}]: "
                        f"{file_obj.original_filename} - {file_obj.processing_error}"
                    )
                    return _should_halt_job(processed_count, error_count, ERROR_THRESHOLD, MIN_SAMPLE_SIZE)

                thumbnail_path = None
                file_path = Path(file_obj.storage_path or file_obj.original_path)
                if file_path.suffix.lower() in THUMBNAIL_EXTENSIONS:
                    thumb_path = generate_thumbnail(
                        source_path=file_path,
                        thumb_dir=thumbnails_dir,
                        size='medium',
                        file_id=file_obj.id
                    )
                    if thumb_path:
                        # Forward slashes: the frontend uses this as a URL path.
                        thumbnail_path = thumb_path.relative_to(thumbnails_dir.parent).as_posix()
                    else:
                        logger.warning(f"Thumbnail generation failed for {file_obj.original_filename}")

                pending_updates.append({
                    'file_id': file_obj.id,
                    'result': result,
                    'thumbnail_path': thumbnail_path
                })
                return False

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                while True:
                    # Keep a bounded number of files in flight. Submitting
                    # everything up front would make pause and cancel wait
                    # for the whole job to finish.
                    while stop_status is None and next_index < len(queue) and len(in_flight) < max_workers * 2:
                        file_id, path, original_name = queue[next_index]
                        next_index += 1
                        future = executor.submit(
                            process_single_file, path, min_year, default_tz, original_name
                        )
                        in_flight[future] = file_id

                    if not in_flight:
                        break

                    done, _ = wait(list(in_flight), return_when=FIRST_COMPLETED)

                    if stop_status == 'superseded':
                        # Another task owns the job now; it will redo these files
                        for future in done:
                            in_flight.pop(future)
                        continue

                    for future in done:
                        if record(future) and stop_status is None:
                            stop_status = 'halted'

                    if len(pending_updates) >= BATCH_COMMIT_SIZE:
                        _commit_pending_updates(db, pending_updates)
                        pending_updates = []
                    db.session.commit()

                    if stop_status is None:
                        # Pick up pause/cancel requests and newer runners
                        db.session.refresh(job)
                        if not _still_runner(db, job_id, token):
                            stop_status = 'superseded'
                            pending_updates = []
                        elif job.status in (JobStatus.CANCELLED, JobStatus.PAUSED):
                            stop_status = job.status.value

            if stop_status == 'superseded':
                db.session.rollback()
                logger.info(f"Job {job_id}: a newer task took over; this one is stopping")
                return {'job_id': job_id, 'status': 'superseded', 'processed': processed_count}

            # Everything that finished is kept, whatever the reason for stopping
            if pending_updates:
                _commit_pending_updates(db, pending_updates)
            job.progress_current = processed_count
            db.session.commit()

            if stop_status == 'halted':
                error_rate = error_count / processed_count
                job.status = JobStatus.HALTED
                job.error_message = (
                    f"Error rate {error_count}/{processed_count} "
                    f"({error_rate:.1%}) exceeded {ERROR_THRESHOLD:.1%} threshold"
                )
                job.completed_at = datetime.now(timezone.utc)
                db.session.commit()
                _release_job(db, job_id, token)
                logger.error(f"Job {job_id} halted due to error threshold")
                return {
                    'job_id': job_id,
                    'status': 'halted',
                    'processed': processed_count,
                    'errors': error_count
                }

            if stop_status in ('paused', 'cancelled'):
                _release_job(db, job_id, token)
                logger.info(f"Job {job_id} {stop_status} at {processed_count}/{job.progress_total}")
                return {
                    'job_id': job_id,
                    'status': stop_status,
                    'processed': processed_count
                }

            # Detect and mark duplicate groups based on SHA256 hash
            _mark_duplicate_groups(db, job)

            # Detect perceptual duplicates (near-matches via pHash comparison)
            detect_perceptual_duplicates(job.files)

            # A pause or cancel that arrived during duplicate detection is too
            # late to act on: the work is done, so the job completes.
            job.status = JobStatus.COMPLETED
            job.completed_at = datetime.now(timezone.utc)
            job.current_filename = None
            job.progress_current = processed_count
            db.session.commit()
            _release_job(db, job_id, token)
            logger.info(
                f"Job {job_id} completed successfully: "
                f"{processed_count} files processed, {error_count} errors"
            )

            return {
                'job_id': job_id,
                'status': 'completed',
                'processed': processed_count,
                'errors': error_count
            }

        except Exception as e:
            logger.error(f"Job {job_id} failed with exception: {e}", exc_info=True)
            _mark_job_failed(db, job_id, e)
            raise


@huey.task()
def health_check() -> dict:
    """
    Simple health check task to verify worker is running.

    Can be called from web app to confirm queue is operational.
    """
    return {
        'status': 'ok',
        'timestamp': datetime.now(timezone.utc).isoformat()
    }


def enqueue_import_job(job_id: int) -> str:
    """
    Helper function to enqueue a job from web app.

    Args:
        job_id: ID of the Job record to process

    Returns:
        Huey task ID (can be used to check status)
    """
    result = process_import_job(job_id)
    return result.id  # Huey task ID


@huey.task()
def process_export_job(job_id: int) -> dict:
    """
    Process an export job by copying non-discarded files to organized output directories.

    Implements complete export pipeline:
    1. Fetch job and associated files from database
    2. Update job status to RUNNING
    3. Auto-generate tags for all files to be exported
    4. Query non-discarded files not yet exported
    5. For each file:
       - Generate output path (year-based or unknown/)
       - Copy to output location with collision resolution
       - Write corrected metadata (timestamp + tags) to OUTPUT file
       - Set File.output_path after successful copy
    6. Track progress with pause/cancel support
    7. Update job status to COMPLETED or FAILED

    Args:
        job_id: ID of the export Job record to process

    Returns:
        Dictionary with result info:
        {
            'job_id': int,
            'status': str,
            'processed': int,
            'errors': int (if any)
        }
    """
    from app.lib.export import generate_output_filename, copy_file_to_output
    from app.lib.tagging import apply_auto_tags
    from app.lib.metadata import write_metadata
    from app.routes.upload import get_import_root_for_files

    app = get_app()

    with app.app_context():
        from app import db

        # Fetch job
        job = db.session.get(Job, job_id)
        if job is None:
            logger.error(f"Export job {job_id} not found")
            return {'error': f'Job {job_id} not found'}

        if job.status not in STARTABLE_STATES:
            logger.info(f"Export job {job_id} is {job.status.value}; not starting")
            return {'job_id': job_id, 'status': job.status.value, 'processed': job.progress_current}

        token = _claim_job(db, job_id)

        # Check if this is a resume (job already has started_at)
        is_resume = job.started_at is not None

        # Update to RUNNING
        job.status = JobStatus.RUNNING
        if not is_resume:
            job.started_at = datetime.now(timezone.utc)
            job.error_count = 0
        db.session.commit()

        try:
            # Get output directory from settings or config
            from app.models import Setting
            output_dir_setting = Setting.query.filter_by(key='output_directory').first()
            if output_dir_setting:
                output_base = Path(output_dir_setting.value)
            else:
                output_base = Path(app.config['OUTPUT_FOLDER'])

            tz_name = resolve_timezone_name(app)
            logger.info(f"Export job {job_id}: output directory = {output_base}, timezone = {tz_name}")

            # Query files to export using windowed approach for memory efficiency
            # Resume support: only process files without output_path set
            files_to_export = File.query.join(File.jobs).filter(
                Job.id == job_id,
                File.discarded == False,
                File.processing_error.is_(None),  # Skip failed files
                File.output_path.is_(None)  # Not yet exported
            ).order_by(
                File.final_timestamp.asc().nullslast(),
                File.detected_timestamp.asc().nullslast(),
                File.original_filename.asc()
            ).all()

            # Track how many were already processed (for resume)
            all_files_count = File.query.join(File.jobs).filter(
                Job.id == job_id,
                File.discarded == False,
                File.processing_error.is_(None)
            ).count()
            already_exported = all_files_count - len(files_to_export)

            # Set progress total
            job.progress_total = all_files_count

            if already_exported > 0:
                logger.info(f"Export job {job_id} RESUME: {already_exported}/{all_files_count} already exported, {len(files_to_export)} remaining")
                job.progress_current = already_exported
            else:
                logger.info(f"Export job {job_id} START: {all_files_count} files to export")

            db.session.commit()

            if len(files_to_export) == 0:
                logger.warning(f"Export job {job_id} has no files to export")
                job.status = JobStatus.COMPLETED
                job.completed_at = datetime.now(timezone.utc)
                db.session.commit()
                _release_job(db, job_id, token)
                return {
                    'job_id': job_id,
                    'status': 'completed',
                    'processed': already_exported
                }

            # Pre-export: Auto-generate tags for all files to be exported
            # Get import root if available (None for browser uploads)
            # The root is stored against the import job, not this export job
            import_root = get_import_root_for_files([f.id for f in files_to_export])
            tag_result = apply_auto_tags(db, files_to_export, import_root)
            logger.info(f"Export job {job_id}: Auto-tags applied - {tag_result}")
            db.session.commit()

            # Get batch commit size from config
            batch_size = app.config.get('BATCH_COMMIT_SIZE', 10)

            # Track processing state (offset by already exported for resume)
            processed_count = already_exported
            error_count = job.error_count or 0
            pending_updates = []  # Track files for batch commit
            metadata_failures = 0

            # Process files sequentially (no threading needed for file copy)
            for file_obj in files_to_export:
                try:
                    # Generate output path
                    output_path = generate_output_filename(file_obj, output_base, tz_name)

                    # Get source path (prefer storage_path, fall back to original_path)
                    source_path = Path(file_obj.storage_path or file_obj.original_path)

                    # Copy file with collision resolution
                    final_output_path = copy_file_to_output(source_path, output_path)

                    # Get timestamp for metadata write (prefer final, fall back to detected)
                    timestamp = file_obj.final_timestamp or file_obj.detected_timestamp

                    # Get tag names for this file
                    tag_names = [tag.name for tag in file_obj.tags]

                    # Write corrected metadata to the OUTPUT copy (not source)
                    # The copy itself is good either way, so a failed metadata
                    # write is counted and reported rather than failing the file.
                    if not write_metadata(final_output_path, timestamp=timestamp,
                                          tag_names=tag_names, tz_name=tz_name):
                        metadata_failures += 1
                        logger.warning(
                            f"Exported {file_obj.original_filename} without metadata update "
                            f"({final_output_path})"
                        )

                    # Set output_path on file object
                    file_obj.output_path = str(final_output_path)

                    # Track for batch commit
                    pending_updates.append(file_obj.id)

                    processed_count += 1

                    # Update progress tracking
                    job.progress_current = processed_count
                    job.current_filename = file_obj.original_filename

                    # Commit progress frequently for responsive UI (first 20 or every 5)
                    if processed_count <= 20 or processed_count % 5 == 0:
                        db.session.commit()

                except Exception as e:
                    # Track error on file and job
                    error_count += 1
                    job.error_count = error_count
                    file_obj.processing_error = f"Export error: {str(e)[:500]}"
                    logger.error(
                        f"File export error [{error_count}/{processed_count}]: "
                        f"{file_obj.original_filename} - {e}"
                    )

                    processed_count += 1
                    job.progress_current = processed_count

                    # Check error threshold
                    if _should_halt_job(processed_count, error_count, ERROR_THRESHOLD, MIN_SAMPLE_SIZE):
                        error_rate = error_count / processed_count
                        job.status = JobStatus.HALTED
                        job.error_message = (
                            f"Error rate {error_count}/{processed_count} "
                            f"({error_rate:.1%}) exceeded {ERROR_THRESHOLD:.1%} threshold"
                        )
                        job.completed_at = datetime.now(timezone.utc)
                        db.session.commit()
                        _release_job(db, job_id, token)
                        logger.error(f"Export job {job_id} halted due to error threshold")
                        return {
                            'job_id': job_id,
                            'status': 'halted',
                            'processed': processed_count,
                            'errors': error_count
                        }

                # Batch commit for performance
                if len(pending_updates) >= batch_size:
                    db.session.commit()
                    pending_updates = []

                # Check for cancellation/pause AFTER processing each file
                db.session.commit()
                db.session.refresh(job)
                if not _still_runner(db, job_id, token):
                    logger.info(f"Export job {job_id}: a newer task took over; this one is stopping")
                    return {'job_id': job_id, 'status': 'superseded', 'processed': processed_count}
                if job.status in (JobStatus.CANCELLED, JobStatus.PAUSED):
                    job.progress_current = processed_count
                    db.session.commit()
                    _release_job(db, job_id, token)
                    logger.info(f"Export job {job_id} {job.status.value} at {processed_count}/{job.progress_total}")
                    return {
                        'job_id': job_id,
                        'status': job.status.value,
                        'processed': processed_count
                    }

            # Commit any remaining pending updates
            if pending_updates:
                db.session.commit()

            # Finalize job - ensure progress reflects actual count
            job.status = JobStatus.COMPLETED
            job.completed_at = datetime.now(timezone.utc)
            job.current_filename = None
            job.progress_current = processed_count  # Ensure final count is saved
            if metadata_failures:
                job.error_message = (
                    f"{metadata_failures} file(s) were copied but their metadata "
                    f"could not be updated (see worker log)"
                )
            db.session.commit()
            _release_job(db, job_id, token)
            logger.info(
                f"Export job {job_id} completed successfully: "
                f"{processed_count} files exported, {error_count} errors, "
                f"{metadata_failures} metadata write failures"
            )

            return {
                'job_id': job_id,
                'status': 'completed',
                'processed': processed_count,
                'errors': error_count,
                'metadata_failures': metadata_failures
            }

        except Exception as e:
            logger.error(f"Export job {job_id} failed with exception: {e}", exc_info=True)
            _mark_job_failed(db, job_id, e)
            raise


def enqueue_export_job(job_id: int) -> str:
    """
    Helper function to enqueue an export job from web app.

    Args:
        job_id: ID of the export Job record to process

    Returns:
        Huey task ID (can be used to check status)
    """
    result = process_export_job(job_id)
    return result.id  # Huey task ID
