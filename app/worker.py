import logging
import time
import redis
from uuid import UUID
from datetime import datetime, timedelta, timezone
from sqlalchemy import delete

from app.config import ENABLE_NER, JOB_RETENTION_HOURS, MAX_ATTEMPTS, PROCESSING_KEY, QUEUE_KEY
from app.db import SessionLocal
from app.masking import mask_text
from app.models import Job
from app.redis_client import redis_client

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("worker")
CLEANUP_INTERVAL = 600  # saniye

def run_masking(text: str) -> str:
    text = mask_text(text)
    if ENABLE_NER:
        from app.ner import mask_names

        text = mask_names(text)
    return text

def process(job_id: str) -> str:
    """İşi işler ve son durumu döner: done, failed, queued (tekrar denenecek) ya da missing."""
    with SessionLocal() as db:
        job = db.get(Job, UUID(job_id))
        if job is None:
            log.warning("job %s not found", job_id)
            return "missing"
        if job.status in ("done", "failed"):
            log.info("job %s already %s, skipping", job_id, job.status)
            return job.status

        job.status = "processing"
        job.attempts += 1
        db.commit()
        try:
            job.result_text = run_masking(job.input_text)
            job.status = "done"
            job.input_text = None  # ham metin artık gerekmiyor
        except Exception:
            log.exception("job %s failed (attempt %s/%s)", job_id, job.attempts, MAX_ATTEMPTS)
            job.status = "queued" if job.attempts < MAX_ATTEMPTS else "failed"
        db.commit()
        log.info("job %s -> %s", job_id, job.status)
        return job.status


def handle(job_id: str) -> None:
    try:
        status = process(job_id)
    except Exception:
        log.exception("unexpected error for job %s, requeueing", job_id)
        status = "queued"
        time.sleep(2)

    pipe = redis_client.pipeline()  # tek seferde (atomik) uygulanır
    pipe.lrem(PROCESSING_KEY, 1, job_id)
    if status == "queued":
        pipe.lpush(QUEUE_KEY, job_id)
    pipe.execute()

def cleanup_old_jobs() -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=JOB_RETENTION_HOURS)
    with SessionLocal() as db:
        result = db.execute(
            delete(Job).where(Job.status.in_(("done", "failed")), Job.updated_at < cutoff)
        )
        db.commit()
        return result.rowcount

def recover_in_flight() -> None:
    count = 0
    while redis_client.lmove(PROCESSING_KEY, QUEUE_KEY, "LEFT", "RIGHT"):
        count += 1
    if count:
        log.warning("recovered %s in-flight job(s) from a previous run", count)


def main() -> None:
    if ENABLE_NER:
        from app.ner import load_model

        load_model()
        
    log.info("worker started")
    recover_in_flight()
    last_cleanup = float("-inf")
    while True:
        if time.time() - last_cleanup > CLEANUP_INTERVAL:
            count = cleanup_old_jobs()
            if count:
                log.info("cleaned up %s old job(s)", count)
            last_cleanup = time.time()
        try:
            job_id = redis_client.blmove(QUEUE_KEY, PROCESSING_KEY, 5, "RIGHT", "LEFT")
        except redis.exceptions.RedisError:
            log.exception("redis error, retrying in 2s")
            time.sleep(2)
            continue
        if job_id is None:
            continue
        handle(job_id)


if __name__ == "__main__":
    main()