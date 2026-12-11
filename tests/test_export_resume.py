"""Resuming a paused job must re-enqueue the task that matches its type."""
import pytest

from app import db
from app.models import Job, JobStatus


@pytest.mark.parametrize('job_type,expected', [('export', 'export'), ('import', 'import')])
def test_resume_enqueues_matching_task(app, monkeypatch, job_type, expected):
    import app.routes.jobs as jobs_routes
    import app.tasks as tasks

    called = []
    monkeypatch.setattr(jobs_routes, 'enqueue_import_job', lambda job_id: called.append(('import', job_id)))
    monkeypatch.setattr(tasks, 'enqueue_export_job', lambda job_id: called.append(('export', job_id)))

    with app.app_context():
        job = Job(job_type=job_type, status=JobStatus.PAUSED)
        db.session.add(job)
        db.session.commit()
        job_id = job.id

    response = app.test_client().post(f'/api/jobs/{job_id}/control', json={'action': 'resume'})

    assert response.status_code == 200
    assert called == [(expected, job_id)]
