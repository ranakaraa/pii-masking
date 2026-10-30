import logging
import time
import redis
from uuid import UUID

from app.config import QUEUE_KEY
from app.db import SessionLocal
from app.masking import mask_text
from app.models import Job
from app.redis_client import redis_client

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("worker")


def process(job_id: str) -> None:
    with SessionLocal() as db:
        job = db.get(Job, UUID(job_id))
        if job is None:
            log.warning("job %s not found", job_id)
            return
        job.status = "processing"
        db.commit()
        try:
            job.result_text = mask_text(job.input_text)
            job.status = "done"
        except Exception:
            log.exception("job %s failed", job_id)
            job.status = "failed"
        db.commit()
        log.info("job %s -> %s", job_id, job.status)


def main() -> None:
    log.info("worker started")
    while True:
        try:
            item = redis_client.brpop(QUEUE_KEY, timeout=5)
        except redis.exceptions.RedisError:
            log.exception("redis error, retrying in 2s")
            time.sleep(2)
            continue
        if item is None:
            continue
        _, job_id = item
        try:
            process(job_id)
        except Exception:
            log.exception("unexpected error for job %s", job_id)


if __name__ == "__main__":
    main()