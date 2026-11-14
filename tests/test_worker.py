import uuid
import logging
from datetime import datetime, timedelta, timezone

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

def test_process_clears_input_text_after_done(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    job_id = _create_job(session_factory, "Mail: ayse@example.com")

    worker.process(job_id)

    assert _get_job(session_factory, job_id).input_text is None


def test_process_keeps_input_text_when_requeued(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)

    def boom(text):
        raise RuntimeError("masking failed")

    monkeypatch.setattr(worker, "mask_text", boom)
    job_id = _create_job(session_factory, "merhaba")

    assert worker.process(job_id) == "queued"
    assert _get_job(session_factory, job_id).input_text == "merhaba"


def _create_aged_job(session_factory, status, age_hours):
    with session_factory() as db:
        moment = datetime.now(timezone.utc) - timedelta(hours=age_hours)
        job = Job(input_text="x", status=status, created_at=moment, updated_at=moment)
        db.add(job)
        db.commit()
        return str(job.id)


def test_cleanup_deletes_old_finished_jobs(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    monkeypatch.setattr(worker, "JOB_RETENTION_HOURS", 24)
    old_done = _create_aged_job(session_factory, "done", 48)
    old_failed = _create_aged_job(session_factory, "failed", 48)

    assert worker.cleanup_old_jobs() == 2

    assert _get_job(session_factory, old_done) is None
    assert _get_job(session_factory, old_failed) is None


def test_cleanup_keeps_recent_and_unfinished_jobs(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    monkeypatch.setattr(worker, "JOB_RETENTION_HOURS", 24)
    recent_done = _create_aged_job(session_factory, "done", 1)
    old_queued = _create_aged_job(session_factory, "queued", 100)
    old_processing = _create_aged_job(session_factory, "processing", 100)

    assert worker.cleanup_old_jobs() == 0

    for job_id in (recent_done, old_queued, old_processing):
        assert _get_job(session_factory, job_id) is not None

def test_process_does_not_log_job_text(session_factory, monkeypatch, caplog):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    job_id = _create_job(session_factory, "Mail: ayse@example.com")

    with caplog.at_level(logging.INFO, logger="worker"):
        worker.process(job_id)

    logged = " ".join(r.getMessage() + str(r.__dict__) for r in caplog.records)
    assert job_id in logged
    assert "ayse@example.com" not in logged