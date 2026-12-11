"""End-to-end export tests: local-time output, folder tags, re-export."""
import shutil
from datetime import datetime
from pathlib import Path

import pytest

from tests.conftest import MINIMAL_JPEG

exiftool_missing = shutil.which('exiftool') is None
needs_exiftool = pytest.mark.skipif(exiftool_missing, reason='exiftool not installed')


@pytest.fixture
def export_env(app, monkeypatch, tmp_path):
    """Completed import job of two server-path files, ready to export."""
    from app import db, tasks
    from app.models import File, Job, JobStatus, Setting, ConfidenceLevel

    monkeypatch.setattr(tasks, 'get_app', lambda: app)
    # Run the task inline instead of queueing it
    monkeypatch.setattr(tasks, 'enqueue_export_job',
                        lambda job_id: tasks.process_export_job.call_local(job_id) and 'inline')

    root = tmp_path / 'library'
    (root / 'Korea' / 'Seoul').mkdir(parents=True)
    out = tmp_path / 'out'

    sources = [root / 'Korea' / 'Seoul' / 'a.jpg', root / 'b.jpg']
    for src in sources:
        src.write_bytes(MINIMAL_JPEG)

    job = Job(job_type='import', status=JobStatus.COMPLETED)
    db.session.add(job)
    db.session.flush()

    # 20:30 on New Year's Eve in New York, stored as naive UTC
    stored = [datetime(2024, 1, 1, 1, 30, 0), datetime(2024, 7, 4, 16, 0, 0)]
    files = []
    for src, ts in zip(sources, stored):
        f = File(original_filename=src.name, original_path=str(src), storage_path=str(src),
                 detected_timestamp=ts, confidence=ConfidenceLevel.HIGH,
                 file_hash_sha256=src.name * 8)
        db.session.add(f)
        files.append(f)
    job.files = files

    db.session.add(Setting(key=f'job_{job.id}_import_root', value=str(root)))
    db.session.add(Setting(key='output_directory', value=str(out)))
    db.session.add(Setting(key='timezone', value='America/New_York'))
    db.session.commit()

    return {'job_id': job.id, 'out': out, 'file_ids': [f.id for f in files]}


def exported_files(out: Path):
    return sorted(str(p.relative_to(out)) for p in out.rglob('*') if p.is_file())


@needs_exiftool
class TestExportFlow:
    def test_export_uses_settings_timezone_for_names(self, client, export_env):
        resp = client.post(f"/api/jobs/{export_env['job_id']}/export", json={})
        assert resp.status_code == 200, resp.get_json()

        assert exported_files(export_env['out']) == [
            '2023/20231231_203000.jpg',
            '2024/20240704_120000.jpg',
        ]

    def test_export_writes_local_exif_time_with_offset(self, client, export_env):
        import exiftool

        client.post(f"/api/jobs/{export_env['job_id']}/export", json={})
        target = export_env['out'] / '2023' / '20231231_203000.jpg'

        with exiftool.ExifToolHelper() as et:
            meta = et.get_metadata(str(target))[0]

        assert meta['EXIF:DateTimeOriginal'] == '2023:12:31 20:30:00'
        assert meta['EXIF:OffsetTimeOriginal'] == '-05:00'

    def test_folder_tags_applied_from_import_root(self, client, app, export_env):
        from app import db
        from app.models import File

        client.post(f"/api/jobs/{export_env['job_id']}/export", json={})

        db.session.expire_all()
        nested = db.session.get(File, export_env['file_ids'][0])
        top = db.session.get(File, export_env['file_ids'][1])
        assert sorted(t.name for t in nested.tags) == ['korea', 'seoul']
        assert top.tags == []

    def test_second_export_replaces_first(self, client, app, export_env):
        from app import db
        from app.models import File

        first = client.post(f"/api/jobs/{export_env['job_id']}/export", json={})
        assert first.status_code == 200
        before = exported_files(export_env['out'])

        # Correct one timestamp, then export again
        db.session.expire_all()
        f = db.session.get(File, export_env['file_ids'][1])
        f.final_timestamp = datetime(2022, 3, 1, 15, 0, 0)  # 10:00 New York
        db.session.commit()

        second = client.post(f"/api/jobs/{export_env['job_id']}/export", json={})
        assert second.status_code == 200
        assert second.get_json()['file_count'] == 2

        after = exported_files(export_env['out'])
        assert after == ['2022/20220301_100000.jpg', '2023/20231231_203000.jpg']
        assert len(after) == len(before)  # replaced, not duplicated with _001

    def test_export_refused_while_another_is_active(self, client, app, export_env):
        from app import db
        from app.models import Job, JobStatus

        import_job = db.session.get(Job, export_env['job_id'])
        running = Job(job_type='export', status=JobStatus.RUNNING)
        running.files = list(import_job.files)
        db.session.add(running)
        db.session.commit()

        resp = client.post(f"/api/jobs/{export_env['job_id']}/export", json={})
        assert resp.status_code == 409
        assert not export_env['out'].exists() or exported_files(export_env['out']) == []


class TestApiTimestamps:
    def test_file_timestamps_carry_utc_offset(self, client, app):
        from app import db
        from app.models import File, Job, JobStatus

        job = Job(job_type='import', status=JobStatus.COMPLETED)
        f = File(original_filename='a.jpg', original_path='a.jpg',
                 detected_timestamp=datetime(2024, 1, 1, 1, 30, 0))
        job.files = [f]
        db.session.add_all([job, f])
        db.session.commit()

        listing = client.get(f'/api/jobs/{job.id}/files?mode=unreviewed&offset=0').get_json()
        assert listing['files'][0]['detected_timestamp'] == '2024-01-01T01:30:00+00:00'

        detail = client.get(f'/api/files/{f.id}').get_json()
        assert detail['detected_timestamp'] == '2024-01-01T01:30:00+00:00'

    def test_review_normalises_offset_to_utc(self, client, app):
        from app import db
        from app.models import File

        f = File(original_filename='a.jpg', original_path='a.jpg')
        db.session.add(f)
        db.session.commit()

        resp = client.post(f'/api/files/{f.id}/review',
                           json={'final_timestamp': '2024-06-01T08:00:00+09:00'})
        assert resp.status_code == 200
        assert resp.get_json()['final_timestamp'] == '2024-05-31T23:00:00+00:00'

        db.session.expire_all()
        assert db.session.get(File, f.id).final_timestamp == datetime(2024, 5, 31, 23, 0, 0)
