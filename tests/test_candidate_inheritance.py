"""Discarding a group member passes its date candidates to the files that stay."""
import json

from app import db
from app.models import File, Job, JobStatus


def _group(app, field):
    with app.app_context():
        job = Job(job_type='import', status=JobStatus.COMPLETED)
        keep = File(original_filename='keep.jpg', original_path='keep.jpg',
                    timestamp_candidates=json.dumps([{'timestamp': '2020-01-01T00:00:00', 'source': 'File:FileModifyDate'}]),
                    **{field: 'g1'})
        drop = File(original_filename='drop.jpg', original_path='drop.jpg',
                    timestamp_candidates=json.dumps([{'timestamp': '2019-06-04T14:41:00', 'source': 'EXIF:DateTimeOriginal'}]),
                    **{field: 'g1'})
        job.files.extend([keep, drop])
        db.session.add(job)
        db.session.commit()
        return keep.id, drop.id


def _sources(app, file_id):
    with app.app_context():
        return {c['source'] for c in json.loads(db.session.get(File, file_id).timestamp_candidates)}


def test_single_discard_passes_candidates_to_kept_duplicate(app):
    keep_id, drop_id = _group(app, 'exact_group_id')

    response = app.test_client().post(f'/api/files/{drop_id}/discard')

    assert response.status_code == 200
    assert _sources(app, keep_id) == {'File:FileModifyDate', 'EXIF:DateTimeOriginal'}


def test_similar_resolve_passes_candidates_to_kept_file(app):
    keep_id, drop_id = _group(app, 'similar_group_id')

    response = app.test_client().post('/api/similar-groups/g1/resolve', json={'keep_file_ids': [keep_id]})

    assert response.status_code == 200, response.get_json()
    assert _sources(app, keep_id) == {'File:FileModifyDate', 'EXIF:DateTimeOriginal'}
