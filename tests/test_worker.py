import uuid

from app import worker
from app.config import MAX_ATTEMPTS
from app.models import Job


def _create_job(session_factory, text, status="queued"):
    with session_factory() as db:
        job = Job(input_text=text, status=status)
        db.add(job)
        db.commit()
        return str(job.id)


def _get_job(session_factory, job_id):
    with session_factory() as db:
        return db.get(Job, uuid.UUID(job_id))


def test_process_masks_text_and_marks_done(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    job_id = _create_job(session_factory, "Mail: ayse@example.com")

    assert worker.process(job_id) == "done"

    job = _get_job(session_factory, job_id)
    assert job.status == "done"
    assert job.result_text == "Mail: [EMAIL]"
    assert job.attempts == 1


def test_process_requeues_on_first_failure(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)

    def boom(text):
        raise RuntimeError("masking failed")

    monkeypatch.setattr(worker, "mask_text", boom)
    job_id = _create_job(session_factory, "merhaba")

    assert worker.process(job_id) == "queued"

    job = _get_job(session_factory, job_id)
    assert job.status == "queued"
    assert job.attempts == 1
    assert job.result_text is None


def test_process_marks_failed_after_max_attempts(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)

    def boom(text):
        raise RuntimeError("masking failed")

    monkeypatch.setattr(worker, "mask_text", boom)
    job_id = _create_job(session_factory, "merhaba")

    results = [worker.process(job_id) for _ in range(MAX_ATTEMPTS)]

    assert results[-1] == "failed"
    job = _get_job(session_factory, job_id)
    assert job.status == "failed"
    assert job.attempts == MAX_ATTEMPTS


def test_process_skips_already_done_job(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    job_id = _create_job(session_factory, "merhaba", status="done")

    assert worker.process(job_id) == "done"
    assert _get_job(session_factory, job_id).attempts == 0


def test_process_unknown_job_returns_missing(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    assert worker.process(str(uuid.uuid4())) == "missing"