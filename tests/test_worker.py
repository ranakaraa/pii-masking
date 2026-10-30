import uuid

from app import worker
from app.models import Job


def _create_job(session_factory, text):
    with session_factory() as db:
        job = Job(input_text=text)
        db.add(job)
        db.commit()
        return str(job.id)


def test_process_masks_text_and_marks_done(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    job_id = _create_job(session_factory, "Mail: ayse@example.com")

    worker.process(job_id)

    with session_factory() as db:
        job = db.get(Job, uuid.UUID(job_id))
        assert job.status == "done"
        assert job.result_text == "Mail: [EMAIL]"


def test_process_marks_failed_when_masking_raises(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)

    def boom(text):
        raise RuntimeError("masking failed")

    monkeypatch.setattr(worker, "mask_text", boom)
    job_id = _create_job(session_factory, "merhaba")

    worker.process(job_id)

    with session_factory() as db:
        job = db.get(Job, uuid.UUID(job_id))
        assert job.status == "failed"
        assert job.result_text is None


def test_process_ignores_unknown_job(session_factory, monkeypatch):
    monkeypatch.setattr(worker, "SessionLocal", session_factory)
    worker.process(str(uuid.uuid4()))  # hata firlatmamali