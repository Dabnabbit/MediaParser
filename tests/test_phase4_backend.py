"""Tests for bulk review scoping, debug endpoint gating and query fixes."""
from datetime import datetime

import pytest


@pytest.fixture
def review_job(app):
    """One job with a file in each situation bulk review must tell apart."""
    from app import db
    from app.models import ConfidenceLevel, File, Job, JobStatus

    def f(name, **kw):
        kw.setdefault('confidence', ConfidenceLevel.HIGH)
        kw.setdefault('detected_timestamp', datetime(2024, 1, 1, 12, 0, 0))
        return File(original_filename=name, original_path=name, **kw)

    files = {
        'plain': f('plain.jpg'),
        'plain_low': f('low.jpg', confidence=ConfidenceLevel.LOW),
        'dupe_a': f('dupe_a.jpg', exact_group_id='g1', exact_group_confidence='high'),
        'dupe_b': f('dupe_b.jpg', exact_group_id='g1', exact_group_confidence='high'),
        'failed': f('failed.jpg', processing_error='boom'),
        'manual': f('manual.jpg', reviewed_at=datetime(2024, 2, 1),
                    final_timestamp=datetime(2020, 5, 5, 5, 5, 5)),
    }
    job = Job(job_type='import', status=JobStatus.COMPLETED)
    job.files = list(files.values())
    db.session.add(job)
    db.session.commit()
    return job.id, {k: v.id for k, v in files.items()}


def reviewed_names(job_id):
    from app import db
    from app.models import File, Job

    db.session.expire_all()
    return sorted(f.original_filename for f in db.session.get(Job, job_id).files if f.reviewed_at)


class TestBulkReviewScope:
    def test_filtered_scope_stays_inside_the_mode(self, client, review_job):
        job_id, _ = review_job
        resp = client.post(f'/api/jobs/{job_id}/bulk-review', json={
            'action': 'mark_reviewed', 'scope': 'filtered',
            'filter_params': {'mode': 'unreviewed', 'confidence': 'high,medium,low,none'},
        })
        assert resp.status_code == 200
        assert resp.get_json()['affected_count'] == 2
        # Duplicates and the failed file are untouched
        assert reviewed_names(job_id) == ['low.jpg', 'manual.jpg', 'plain.jpg']

    def test_filtered_scope_honours_confidence_filter(self, client, review_job):
        job_id, _ = review_job
        resp = client.post(f'/api/jobs/{job_id}/bulk-review', json={
            'action': 'mark_reviewed', 'scope': 'filtered',
            'filter_params': {'mode': 'unreviewed', 'confidence': 'high'},
        })
        assert resp.get_json()['affected_count'] == 1
        assert reviewed_names(job_id) == ['manual.jpg', 'plain.jpg']

    def test_filtered_scope_requires_mode(self, client, review_job):
        job_id, _ = review_job
        resp = client.post(f'/api/jobs/{job_id}/bulk-review', json={
            'action': 'mark_reviewed', 'scope': 'filtered', 'filter_params': {},
        })
        assert resp.status_code == 400
        assert reviewed_names(job_id) == ['manual.jpg']

    def test_confidence_scope_with_mode(self, client, review_job):
        job_id, _ = review_job
        resp = client.post(f'/api/jobs/{job_id}/bulk-review', json={
            'action': 'accept_review', 'scope': 'confidence',
            'confidence_level': 'high', 'mode': 'unreviewed',
        })
        assert resp.get_json()['affected_count'] == 1
        assert reviewed_names(job_id) == ['manual.jpg', 'plain.jpg']

    def test_accept_never_overwrites_a_manual_timestamp(self, client, app, review_job):
        from app import db
        from app.models import File

        job_id, ids = review_job
        client.post(f'/api/jobs/{job_id}/bulk-review', json={
            'action': 'accept_review', 'scope': 'confidence', 'confidence_level': 'high',
        })
        db.session.expire_all()
        assert db.session.get(File, ids['manual']).final_timestamp == datetime(2020, 5, 5, 5, 5, 5)


class TestQueryFixes:
    def test_progress_counts_duplicate_groups(self, client, app, review_job):
        from app import db
        from app.models import File, Job

        job_id, _ = review_job
        job = db.session.get(Job, job_id)
        for n in range(2):
            job.files.append(File(original_filename=f'x{n}.jpg', original_path=f'x{n}.jpg', exact_group_id='g2'))
        job.files.append(File(original_filename='solo.jpg', original_path='solo.jpg', exact_group_id='g3'))
        db.session.commit()

        summary = client.get(f'/api/progress/{job_id}').get_json()['summary']
        assert summary['duplicate_groups'] == 2

    def test_bad_paging_values_do_not_error(self, client, review_job):
        job_id, _ = review_job
        assert client.get(f'/api/jobs/{job_id}/files?page=abc&per_page=xyz').status_code == 200

    def test_limit_is_capped(self, client, review_job):
        job_id, _ = review_job
        data = client.get(f'/api/jobs/{job_id}/files?offset=0&limit=999999').get_json()
        assert data['limit'] == 2000


class TestDebugEndpoints:
    def test_disabled_without_explicit_opt_in(self, client, app):
        assert app.config['DEBUG_MODE'] is False
        assert client.post('/api/debug/clear-database').status_code == 403
        assert client.post('/api/debug/clear-storage').status_code == 403
        assert client.get('/api/debug/info').get_json()['enabled'] is False

    def test_run_py_binds_localhost_by_default(self):
        from pathlib import Path

        source = Path(__file__).resolve().parent.parent.joinpath('run.py').read_text()
        assert "'--host', default='127.0.0.1'" in source
