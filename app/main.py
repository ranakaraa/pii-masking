from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db import Base, engine, get_db
from app.models import Job
from app.redis_client import redis_client
from app.schemas import JobCreate, JobOut
from app.config import QUEUE_KEY
from app.security import require_api_key



@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="PII Masking Service", lifespan=lifespan)


@app.get("/health")
def health():
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        redis_client.ping()
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {"status": "ok", "postgres": "ok", "redis": "ok"}


@app.post("/jobs", response_model=JobOut, status_code=202, dependencies=[Depends(require_api_key)])
def create_job(payload: JobCreate, db: Session = Depends(get_db)):
    job = Job(input_text=payload.text)
    db.add(job)
    db.commit()
    redis_client.lpush(QUEUE_KEY, str(job.id))
    return job


@app.get("/jobs/{job_id}", response_model=JobOut, dependencies=[Depends(require_api_key)])
def get_job(job_id: UUID, db: Session = Depends(get_db)):
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job