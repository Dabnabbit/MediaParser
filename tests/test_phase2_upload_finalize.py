"""Tests for upload naming, by-ID file serving and job-scoped finalize."""
import io
import json
from datetime import datetime
from pathlib import Path

import pytest

from tests.conftest import MINIMAL_JPEG


@pytest.fixture
def no_queue(monkeypatch):
    """Create jobs without handing them to the Huey queue."""
    import app.routes.upload as upload_routes
    monkeypatch.setattr(upload_routes, 'enqueue_import_job', lambda job_id: 'inline')


def upload(client, names, paths=None, contents=None):
    data = {
        'files': [(io.BytesIO((contents or {}).get(n, MINIMAL_JPEG)), n) for n in names],
        'timestamps': json.dumps([None] * len(names)),
    }
    if paths is not None:
        data['paths'] = json.dumps(paths)
    return client.post('/api/upload', data=data, content_type='multipart/form-data')


class TestUploadNaming:
    def test_same_name_from_two_folders_kept_separately(self, client, app, no_queue):
        from app.models import File

        resp = upload(
            client,
            ['IMG_0001.jpg', 'IMG_0001.jpg'],
            paths=['Trip/a/IMG_0001.jpg', 'Trip/b/IMG_0001.jpg'],
            contents=None,
        )
        assert resp.status_code == 200, resp.get_json()

        files = File.query.order_by(File.id).all()
        assert len(files) == 2
        assert files[0].storage_path != files[1].storage_path
        assert all(Path(f.storage_path).is_file() for f in files)
        assert [f.original_path for f in files] == ['Trip/a/IMG_0001.jpg', 'Trip/b/IMG_0001.jpg']
        assert [f.original_filename for f in files] == ['IMG_0001.jpg', 'IMG_0001.jpg']

    def test_original_filename_kept_verbatim(self, client, app, no_queue):
        from app.models import File

        names = ['{Korea,Seoul}IMG_1.jpg', '照片.jpg']
        assert upload(client, names).status_code == 200

        files = File.query.order_by(File.id).all()
        assert [f.original_filename for f in files] == names
        # Stored under safe, distinct names that keep the extension
        stored = [Path(f.storage_path).name for f in files]
        assert stored[0] == 'u00000_KoreaSeoulIMG_1.jpg'
        assert stored[1] == 'u00001_file.jpg'

    def test_path_traversal_in_reported_path_is_neutralised(self, client, app, no_queue):
        from app.models import File

        resp = upload(client, ['a.jpg'], paths=['../../etc/a.jpg'])
        assert resp.status_code == 200

        f = File.query.one()
        assert f.original_path == 'etc/a.jpg'
        upload_root = Path(app.config['UPLOAD_FOLDER']).resolve()
        assert upload_root in Path(f.storage_path).resolve().parents

    def test_paths_align_when_server_rejects_a_file(self, client, app, no_queue):
        from app.models import File

        resp = upload(client, ['notes.txt', 'b.jpg'], paths=['P/x/notes.txt', 'P/y/b.jpg'])
        assert resp.status_code == 200

        f = File.query.one()
        assert f.original_filename == 'b.jpg'
        assert f.original_path == 'P/y/b.jpg'


class TestUploadFolderTags:
    def test_tags_come_from_folders_below_the_picked_one(self):
        from app.lib.tagging import extract_upload_folder_tags

        assert extract_upload_folder_tags('Photos/Korea/Seoul/a.jpg') == ['korea', 'seoul']
        assert extract_upload_folder_tags('Photos/a.jpg') == []
        assert extract_upload_folder_tags('a.jpg') == []
        assert extract_upload_folder_tags('Photos/DCIM/2024/Trip/a.jpg') == ['trip']
        assert extract_upload_folder_tags('/abs/Korea/a.jpg') == []


class TestFilenameDatesUseOriginalName:
    def test_storage_prefix_does_not_affect_filename_date(self, tmp_path):
        from app.lib.processing import process_single_file

        stored = tmp_path / 'u02019_1215_party.jpg'
        stored.write_bytes(MINIMAL_JPEG)

        result = process_single_file(stored, 2000, 'UTC', original_filename='IMG_20240115_120000.jpg')
        candidates = json.loads(result['timestamp_candidates'])
        filename_dates = [c['timestamp'] for c in candidates if c['source'].startswith('filename')]
        assert filename_dates == ['2024-01-15T12:00:00+00:00']


class TestFileContentRoute:
    def test_serves_server_path_file_by_id(self, client, app, tmp_path):
        from app import db
        from app.models import File

        src = tmp_path / 'library' / 'a.jpg'
        src.parent.mkdir()
        src.write_bytes(MINIMAL_JPEG)
        f = File(original_filename='a.jpg', original_path=str(src), storage_path=str(src),
                 mime_type='image/jpeg')
        db.session.add(f)
        db.session.commit()

        resp = client.get(f'/api/files/{f.id}/content')
        assert resp.status_code == 200
        assert resp.data == MINIMAL_JPEG
        assert resp.mimetype == 'image/jpeg'

    def test_range_request_for_video_playback(self, client, app, tmp_path):
        from app import db
        from app.models import File

        src = tmp_path / 'clip.mp4'
        src.write_bytes(bytes(range(256)) * 4)
        f = File(original_filename='clip.mp4', original_path=str(src), storage_path=str(src),
                 mime_type='video/mp4')
        db.session.add(f)
        db.session.commit()

        resp = client.get(f'/api/files/{f.id}/content', headers={'Range': 'bytes=10-19'})
        assert resp.status_code == 206
        assert resp.data == bytes(range(10, 20))

    def test_missing_file_and_unknown_id(self, client, app):
        from app import db
        from app.models import File

        f = File(original_filename='gone.jpg', original_path='gone.jpg', storage_path='/nonexistent/gone.jpg')
        db.session.add(f)
        db.session.commit()

        assert client.get(f'/api/files/{f.id}/content').status_code == 404
        assert client.get('/api/files/99999/content').status_code == 404

    def test_old_path_route_is_gone(self, client, app):
        assert client.get('/uploads/job_1/a.jpg').status_code == 404


def make_job_pair(db, files, import_root=None):
    """A completed import job and its completed export job over the same files."""
    from app.models import Job, JobStatus, Setting

    imp = Job(job_type='import', status=JobStatus.COMPLETED)
    exp = Job(job_type='export', status=JobStatus.COMPLETED)
    imp.files = list(files)
    exp.files = list(files)
    db.session.add_all([imp, exp])
    db.session.flush()
    if import_root:
        db.session.add(Setting(key=f'job_{imp.id}_import_root', value=str(import_root)))
    db.session.commit()
    return imp, exp


class TestFinalizeScope:
    def test_other_jobs_working_files_survive(self, client, app, tmp_path):
        from app import db
        from app.models import File

        uploads = Path(app.config['UPLOAD_FOLDER'])
        thumbs = Path(app.config['THUMBNAILS_FOLDER'])

        mine = File(original_filename='a.jpg', original_path='a.jpg')
        other = File(original_filename='b.jpg', original_path='b.jpg')
        db.session.add_all([mine, other])
        db.session.flush()
        imp, exp = make_job_pair(db, [mine])

        my_dir = uploads / f'job_{imp.id}'
        other_dir = uploads / 'job_9999'
        for d, f in ((my_dir, mine), (other_dir, other)):
            d.mkdir(parents=True)
            (d / 'u00000_x.jpg').write_bytes(MINIMAL_JPEG)
            f.storage_path = str(d / 'u00000_x.jpg')
            (thumbs / f'{f.id}_thumb.jpg').write_bytes(b'thumb')
        db.session.commit()
        mine_id, other_id = mine.id, other.id

        resp = client.post(f'/api/jobs/{exp.id}/finalize', json={})
        assert resp.status_code == 200, resp.get_json()

        assert not my_dir.exists()
        assert not (thumbs / f'{mine_id}_thumb.jpg').exists()
        assert (other_dir / 'u00000_x.jpg').is_file()
        assert (thumbs / f'{other_id}_thumb.jpg').is_file()
        db.session.expire_all()
        assert db.session.get(File, other_id) is not None
        assert db.session.get(File, mine_id) is None

    def test_delete_sources_only_removes_verified_exports(self, client, app, tmp_path):
        from app import db
        from app.models import File

        root = tmp_path / 'library'
        out = tmp_path / 'out'
        root.mkdir()
        out.mkdir()

        def source(name):
            p = root / name
            p.write_bytes(MINIMAL_JPEG)
            return p

        exported = File(original_filename='ok.jpg', original_path=str(source('ok.jpg')),
                        storage_path=str(root / 'ok.jpg'), output_path=str(out / 'ok.jpg'))
        (out / 'ok.jpg').write_bytes(MINIMAL_JPEG)
        failed = File(original_filename='bad.jpg', original_path=str(source('bad.jpg')),
                      storage_path=str(root / 'bad.jpg'), processing_error='Not a media file')
        discarded = File(original_filename='no.jpg', original_path=str(source('no.jpg')),
                         storage_path=str(root / 'no.jpg'), discarded=True)
        lost = File(original_filename='lost.jpg', original_path=str(source('lost.jpg')),
                    storage_path=str(root / 'lost.jpg'), output_path=str(out / 'lost.jpg'))
        db.session.add_all([exported, failed, discarded, lost])
        db.session.flush()
        imp, exp = make_job_pair(db, [exported, failed, discarded, lost], import_root=root)

        resp = client.post(f'/api/jobs/{exp.id}/finalize', json={'delete_sources': True})
        assert resp.status_code == 200, resp.get_json()
        stats = resp.get_json()['stats']

        assert not (root / 'ok.jpg').exists()
        assert (root / 'bad.jpg').is_file()      # failed processing: never exported
        assert (root / 'no.jpg').is_file()       # discarded: never exported
        assert (root / 'lost.jpg').is_file()     # export recorded but copy is missing
        assert (out / 'ok.jpg').is_file()
        assert stats['sources_deleted'] == 1
        assert stats['sources_skipped_unexported'] == 3

    def test_server_path_originals_untouched_by_default(self, client, app, tmp_path):
        from app import db
        from app.models import File

        root = tmp_path / 'library'
        root.mkdir()
        src = root / 'ok.jpg'
        src.write_bytes(MINIMAL_JPEG)
        out = tmp_path / 'ok_out.jpg'
        out.write_bytes(MINIMAL_JPEG)
        f = File(original_filename='ok.jpg', original_path=str(src), storage_path=str(src),
                 output_path=str(out))
        db.session.add(f)
        db.session.flush()
        imp, exp = make_job_pair(db, [f], import_root=root)

        resp = client.post(f'/api/jobs/{exp.id}/finalize', json={})
        assert resp.status_code == 200
        assert src.is_file()

    def test_unused_tags_removed_and_counts_recomputed(self, client, app):
        from app import db
        from app.models import File, Tag

        mine = File(original_filename='a.jpg', original_path='a.jpg')
        keep = File(original_filename='b.jpg', original_path='b.jpg')
        shared = Tag(name='shared', usage_count=2)
        only_mine = Tag(name='only-mine', usage_count=1)
        mine.tags = [shared, only_mine]
        keep.tags = [shared]
        db.session.add_all([mine, keep, shared, only_mine])
        db.session.flush()
        imp, exp = make_job_pair(db, [mine])

        assert client.post(f'/api/jobs/{exp.id}/finalize', json={}).status_code == 200

        db.session.expire_all()
        tags = {t.name: t.usage_count for t in Tag.query.all()}
        assert tags == {'shared': 1}
