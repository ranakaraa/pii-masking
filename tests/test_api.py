import uuid

from app.config import QUEUE_KEY
from app.models import Job


def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "postgres": "ok", "redis": "ok"}


def test_health_returns_503_when_redis_is_down(client, fake_redis):
    fake_redis.healthy = False
    response = client.get("/health")
    assert response.status_code == 503


def test_create_job_returns_202_and_queued(client):
    response = client.post("/jobs", json={"text": "Mail: ayse@example.com"})
    assert response.status_code == 202
    body = response.json()
    assert body["status"] == "queued"
    assert body["result_text"] is None
    uuid.UUID(body["id"])  # gecerli bir UUID olmali


def test_create_job_does_not_return_input_text(client):
    response = client.post("/jobs", json={"text": "gizli metin"})
    assert "input_text" not in response.json()


def test_create_job_saves_to_db_and_pushes_to_queue(client, session_factory, fake_redis):
    response = client.post("/jobs", json={"text": "merhaba"})
    job_id = response.json()["id"]

    with session_factory() as db:
        job = db.get(Job, uuid.UUID(job_id))
        assert job is not None
        assert job.input_text == "merhaba"
        assert job.status == "queued"

    assert fake_redis.pushed == [(QUEUE_KEY, job_id)]


def test_create_job_rejects_empty_text(client, fake_redis):
    response = client.post("/jobs", json={"text": ""})
    assert response.status_code == 422
    assert fake_redis.pushed == []


def test_create_job_rejects_missing_field(client):
    response = client.post("/jobs", json={"metin": "yanlis alan adi"})
    assert response.status_code == 422


def test_create_job_rejects_too_long_text(client):
    response = client.post("/jobs", json={"text": "a" * 100_001})
    assert response.status_code == 422


def test_get_job_returns_created_job(client):
    job_id = client.post("/jobs", json={"text": "merhaba"}).json()["id"]
    response = client.get(f"/jobs/{job_id}")
    assert response.status_code == 200
    assert response.json()["id"] == job_id
    assert response.json()["status"] == "queued"


def test_get_unknown_job_returns_404(client):
    response = client.get(f"/jobs/{uuid.uuid4()}")
    assert response.status_code == 404


def test_get_job_with_invalid_id_returns_422(client):
    response = client.get("/jobs/not-a-uuid")
    assert response.status_code == 422