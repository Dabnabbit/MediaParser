"""Tests for job control: start guards, pause/cancel/halt, single runner."""
import threading
import time
from pathlib import Path

import pytest

from tests.conftest import MINIMAL_JPEG


@pytest.fixture
def tasks_env(app, monkeypatch, tmp_path):
    """Run tasks inline against the test app, with a controllable file processor."""
    from app import tasks

    monkeypatch.setattr(tasks, 'get_app', lambda: app)
    monkeypatch.setattr(tasks, 'generate_thumbnail', lambda **kw: None)
    monkeypatch.setattr(tasks, 'detect_perceptual_duplicates', lambda files: None)
    app.config['WORKER_THREADS'] = 2
    return tasks


def make_import_job(count, tmp_path, status=None):
    from app import db
    from app.models import File, Job, JobStatus

    job = Job(job_type='import', status=status or JobStatus.PENDING)
    files = []
    for n in range(count):
        src = tmp_path / f'f{n:03d}.jpg'
        src.write_bytes(MINIMAL_JPEG)
        files.append(File(original_filename=src.name, original_path=str(src), storage_path=str(src)))
    job.files = files
    db.session.add(job)
    db.session.commit()
    return job.id


def working(path):
    """A successful result after a short, realistic amount of work.

    Instant fake processing makes the task commit progress in a tight loop,
    which starves the other connection that is trying to write the pause or
    cancel. Real files take far longer than this.
    """
    time.sleep(0.01)
    return ok_result(path)


def ok_result(path):
    return {
        'status': 'success', 'file_path': str(path), 'file_size_bytes': 1,
        'sha256': Path(path).name.ljust(64, '0')[:64], 'perceptual_hash': None,
        'detected_timestamp': None, 'timestamp_source': 'none', 'confidence': 'none',
        'timestamp_candidates': '[]', 'mime_type': 'image/jpeg',
        'image_width': 1, 'image_height': 1, 'error': None,
    }


def error_result(path):
    return {'status': 'error', 'file_path': str(path), 'error': 'boom'}


def job_state(job_id):
    from app import db
    from app.models import Job

    db.session.expire_all()
    return db.session.get(Job, job_id)


def set_status_from_thread(app, job_id, status):
    """Change job status on its own connection, as the web process would."""
    from app import db
    from app.models import Job

    with app.app_context():
        job = db.session.get(Job, job_id)
        job.status = status
        db.session.commit()
        db.session.remove()


class TestStartGuard:
    @pytest.mark.parametrize('status_name', ['CANCELLED', 'PAUSED', 'COMPLETED', 'FAILED', 'HALTED'])
    def test_import_not_started_in_non_startable_state(self, app, tasks_env, tmp_path, monkeypatch, status_name):
        from app.models import JobStatus

        calls = []
        monkeypatch.setattr(tasks_env, 'process_single_file',
                            lambda path, *a: calls.append(path) or ok_result(path))
        status = JobStatus[status_name]
        job_id = make_import_job(3, tmp_path, status=status)

        result = tasks_env.process_import_job.call_local(job_id)

        assert result['status'] == status.value
        assert calls == []
        assert job_state(job_id).status == status

    def test_cancelled_export_not_started(self, app, tasks_env, tmp_path):
        from app import db
        from app.models import Job, JobStatus

        job = Job(job_type='export', status=JobStatus.CANCELLED)
        db.session.add(job)
        db.session.commit()

        result = tasks_env.process_export_job.call_local(job.id)
        assert result['status'] == 'cancelled'
        assert job_state(job.id).status == JobStatus.CANCELLED


class TestImportRun:
    def test_completes_and_releases_runner_token(self, app, tasks_env, tmp_path, monkeypatch):
        from app.models import JobStatus, Setting

        monkeypatch.setattr(tasks_env, 'process_single_file', lambda path, *a: ok_result(path))
        job_id = make_import_job(7, tmp_path)

        result = tasks_env.process_import_job.call_local(job_id)

        assert result == {'job_id': job_id, 'status': 'completed', 'processed': 7, 'errors': 0}
        job = job_state(job_id)
        assert job.status == JobStatus.COMPLETED
        assert job.progress_current == 7
        assert all(f.file_hash_sha256 for f in job.files)
        assert Setting.query.filter_by(key=f'job_{job_id}_runner').count() == 0

    def test_only_a_bounded_number_of_files_in_flight(self, app, tasks_env, tmp_path, monkeypatch):
        lock = threading.Lock()
        state = {'running': 0, 'peak': 0}
        gate = threading.Event()

        def slow(path, *a):
            with lock:
                state['running'] += 1
                state['peak'] = max(state['peak'], state['running'])
            gate.wait(0.02)
            with lock:
                state['running'] -= 1
            return ok_result(path)

        monkeypatch.setattr(tasks_env, 'process_single_file', slow)
        job_id = make_import_job(20, tmp_path)

        tasks_env.process_import_job.call_local(job_id)
        assert state['peak'] <= 2  # WORKER_THREADS

    @pytest.mark.parametrize('status_name', ['PAUSED', 'CANCELLED'])
    def test_pause_and_cancel_stop_handing_out_files(self, app, tasks_env, tmp_path, monkeypatch, status_name):
        from app.models import JobStatus

        target = JobStatus[status_name]
        started = []
        lock = threading.Lock()

        def processor(path, *a):
            with lock:
                started.append(path)
                first = len(started) == 1
            if first:
                # The user hits pause/cancel while the first file is processing
                set_status_from_thread(app, job_id, target)
            return working(path)

        monkeypatch.setattr(tasks_env, 'process_single_file', processor)
        job_id = make_import_job(40, tmp_path)

        result = tasks_env.process_import_job.call_local(job_id)

        assert result['status'] == target.value
        # At most the bounded window (2 workers x 2) plus one refill was started
        assert len(started) <= 8
        job = job_state(job_id)
        assert job.status == target
        # Every file that was started had its result kept
        done = [f for f in job.files if f.file_hash_sha256]
        assert len(done) == len(started) == job.progress_current

    def test_resume_processes_only_remaining_files(self, app, tasks_env, tmp_path, monkeypatch):
        from app.models import JobStatus

        seen = []
        lock = threading.Lock()

        def processor(path, *a):
            with lock:
                seen.append(path)
                first = len(seen) == 1
            if first:
                set_status_from_thread(app, job_id, JobStatus.PAUSED)
            return working(path)

        monkeypatch.setattr(tasks_env, 'process_single_file', processor)
        job_id = make_import_job(30, tmp_path)
        tasks_env.process_import_job.call_local(job_id)
        first_run = len(seen)
        assert 0 < first_run < 30

        # Resume, as the control endpoint does
        set_status_from_thread(app, job_id, JobStatus.RUNNING)
        monkeypatch.setattr(tasks_env, 'process_single_file',
                            lambda path, *a: seen.append(path) or ok_result(path))
        result = tasks_env.process_import_job.call_local(job_id)

        assert result['status'] == 'completed'
        assert len(seen) == 30 and len(set(seen)) == 30   # nothing processed twice
        assert job_state(job_id).progress_current == 30


class TestHalt:
    def test_halt_keeps_finished_results_and_counts_errors_once(self, app, tasks_env, tmp_path, monkeypatch):
        from app.models import JobStatus

        app.config['WORKER_THREADS'] = 1

        def processor(path, *a):
            n = int(Path(path).stem[1:])
            return error_result(path) if n >= 9 else ok_result(path)

        monkeypatch.setattr(tasks_env, 'process_single_file', processor)
        job_id = make_import_job(40, tmp_path)

        result = tasks_env.process_import_job.call_local(job_id)

        assert result['status'] == 'halted'
        job = job_state(job_id)
        assert job.status == JobStatus.HALTED
        ok = [f for f in job.files if f.file_hash_sha256]
        failed = [f for f in job.files if f.processing_error]
        # The 9 good files finished before the halt are all saved, none lost in a batch
        assert len(ok) == 9
        assert len(failed) == job.error_count == result['errors']
        assert len(ok) + len(failed) == job.progress_current < 40

    def test_resume_after_errors_does_not_recount_them(self, app, tasks_env, tmp_path, monkeypatch):
        from app import db
        from app.models import JobStatus

        monkeypatch.setattr(tasks_env, 'process_single_file', lambda path, *a: ok_result(path))
        job_id = make_import_job(20, tmp_path)
        job = job_state(job_id)
        job.files[0].processing_error = 'boom'
        job.files[1].file_hash_sha256 = 'a' * 64
        job.error_count = 1
        job.status = JobStatus.RUNNING
        db.session.commit()

        result = tasks_env.process_import_job.call_local(job_id)

        assert result == {'job_id': job_id, 'status': 'completed', 'processed': 20, 'errors': 1}
        assert job_state(job_id).error_count == 1


class TestSingleRunner:
    def test_older_task_stops_when_a_newer_one_claims_the_job(self, app, tasks_env, tmp_path, monkeypatch):
        from app import db
        from app.models import JobStatus, Setting

        started = []
        lock = threading.Lock()

        def processor(path, *a):
            with lock:
                started.append(path)
                first = len(started) == 1
            if first:
                # A resumed task claims the job while this one is still running
                with app.app_context():
                    Setting.query.filter_by(key=f'job_{job_id}_runner').update({'value': 'newer-task'})
                    db.session.commit()
                    db.session.remove()
            return working(path)

        monkeypatch.setattr(tasks_env, 'process_single_file', processor)
        job_id = make_import_job(40, tmp_path)

        result = tasks_env.process_import_job.call_local(job_id)

        assert result['status'] == 'superseded'
        assert len(started) <= 8
        job = job_state(job_id)
        assert job.status == JobStatus.RUNNING          # left for the newer task
        # The newer task's token is untouched
        assert Setting.query.filter_by(key=f'job_{job_id}_runner').one().value == 'newer-task'


class TestFailure:
    def test_unexpected_error_marks_failed_and_is_not_retried(self, app, tasks_env, tmp_path, monkeypatch):
        from app.models import JobStatus

        def explode(db, job):
            raise RuntimeError('duplicate detection blew up')

        monkeypatch.setattr(tasks_env, 'process_single_file', lambda path, *a: ok_result(path))
        monkeypatch.setattr(tasks_env, '_mark_duplicate_groups', explode)
        job_id = make_import_job(3, tmp_path)

        with pytest.raises(RuntimeError):
            tasks_env.process_import_job.call_local(job_id)

        job = job_state(job_id)
        assert job.status == JobStatus.FAILED
        assert 'blew up' in job.error_message
        assert not tasks_env.process_import_job.retries
        assert not tasks_env.process_export_job.retries

        # Re-running the queued task must not revive a failed job
        result = tasks_env.process_import_job.call_local(job_id)
        assert result['status'] == 'failed'


class TestWorkerConfig:
    def test_worker_uses_flask_env(self, monkeypatch):
        import app as app_module
        from app import tasks

        seen = []
        monkeypatch.setattr(app_module, 'create_app', lambda name='development', **kw: seen.append(name) or object())

        monkeypatch.setenv('FLASK_ENV', 'production')
        tasks.get_app()
        monkeypatch.setenv('FLASK_ENV', 'testing')
        tasks.get_app()
        monkeypatch.delenv('FLASK_ENV')
        tasks.get_app()

        assert seen == ['production', 'development', 'development']
