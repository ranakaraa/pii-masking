from fastapi.testclient import TestClient

from app import main


def test_create_job_without_key_returns_401(client, fake_redis):
    anon = TestClient(main.app)
    response = anon.post("/jobs", json={"text": "merhaba"})
    assert response.status_code == 401
    assert fake_redis.pushed == []


def test_get_job_without_key_returns_401(client):
    anon = TestClient(main.app)
    response = anon.get("/jobs/3f2a9c1e-0000-0000-0000-000000000000")
    assert response.status_code == 401


def test_wrong_key_returns_401(client):
    wrong = TestClient(main.app, headers={"X-API-Key": "yanlis"})
    response = wrong.post("/jobs", json={"text": "merhaba"})
    assert response.status_code == 401


def test_health_does_not_require_key(client):
    anon = TestClient(main.app)
    assert anon.get("/health").status_code == 200