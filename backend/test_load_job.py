import time

import pytest
from fastapi.testclient import TestClient

from app import app
from comtrade import MissingApiKey
from comtrade_gate import hold_ingest_lock, ingest_lock_held, release_ingest_lock
from load_job import reset_load_job

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_job():
    reset_load_job()
    yield
    reset_load_job()


def test_load_status_never_returns_the_api_key(monkeypatch):
    monkeypatch.setenv("COMTRADE_API_KEY", "secret-test-key")
    body = client.get("/api/load").json()
    dumped = str(body)
    assert "secret-test-key" not in dumped
    assert "COMTRADE_API_KEY" not in dumped
    assert body["key_present"] is True
    assert body["status"] == "idle"


def test_missing_key_refuses_load_and_marks_failed(monkeypatch):
    monkeypatch.delenv("COMTRADE_API_KEY", raising=False)
    started = {"n": 0}

    def fake_run(refresh=False):
        started["n"] += 1
        raise AssertionError("bounded loader should not start")

    monkeypatch.setattr("load_job.run_bounded_load", fake_run)
    idle = client.get("/api/load").json()
    assert idle["key_present"] is False
    assert "API key is not set" in idle["message"]
    response = client.post("/api/load", json={"refresh": False})
    assert response.status_code == 400
    assert "API key is not set" in response.json()["detail"]
    failed = client.get("/api/load").json()
    assert failed["status"] == "failed"
    assert "API key is not set" in failed["message"]
    assert started["n"] == 0


def test_default_load_does_not_refresh(monkeypatch):
    monkeypatch.setenv("COMTRADE_API_KEY", "secret-test-key")
    seen = {}

    def fake_run(refresh=False):
        seen["refresh"] = refresh

    monkeypatch.setattr("load_job.run_bounded_load", fake_run)
    response = client.post("/api/load", json={})
    assert response.status_code == 200
    for _ in range(50):
        body = client.get("/api/load").json()
        if body["status"] == "finished":
            break
        time.sleep(0.05)
    assert seen["refresh"] is False
    assert body["status"] == "finished"
    assert body["refresh"] is False


def test_refresh_is_an_explicit_action(monkeypatch):
    monkeypatch.setenv("COMTRADE_API_KEY", "secret-test-key")
    seen = {}

    def fake_run(refresh=False):
        seen["refresh"] = refresh

    monkeypatch.setattr("load_job.run_bounded_load", fake_run)
    response = client.post("/api/load", json={"refresh": True})
    assert response.status_code == 200
    for _ in range(50):
        body = client.get("/api/load").json()
        if body["status"] == "finished":
            break
        time.sleep(0.05)
    assert seen["refresh"] is True
    assert body["refresh"] is True


def test_second_load_is_refused_while_running(monkeypatch):
    monkeypatch.setenv("COMTRADE_API_KEY", "secret-test-key")
    started = {"n": 0}

    def fake_run(refresh=False):
        started["n"] += 1
        time.sleep(0.4)

    monkeypatch.setattr("load_job.run_bounded_load", fake_run)
    first = client.post("/api/load", json={"refresh": False})
    assert first.status_code == 200
    assert first.json()["status"] == "running"
    second = client.post("/api/load", json={"refresh": False})
    assert second.status_code == 409
    assert "already running" in second.json()["detail"]
    assert started["n"] == 1
    for _ in range(50):
        body = client.get("/api/load").json()
        if body["status"] == "finished":
            break
        time.sleep(0.05)
    assert body["status"] == "finished"


def test_second_load_is_refused_while_ingest_lock_is_held(monkeypatch):
    monkeypatch.setenv("COMTRADE_API_KEY", "secret-test-key")
    started = {"n": 0}

    def fake_run(refresh=False):
        started["n"] += 1

    monkeypatch.setattr("load_job.run_bounded_load", fake_run)
    lock_conn = hold_ingest_lock()
    try:
        assert ingest_lock_held() is True
        status = client.get("/api/load").json()
        assert status["status"] == "running"
        response = client.post("/api/load", json={"refresh": False})
        assert response.status_code == 409
        assert "already running" in response.json()["detail"]
        assert started["n"] == 0
    finally:
        release_ingest_lock(lock_conn)
    assert ingest_lock_held() is False


def test_missing_key_error_is_a_finished_failure(monkeypatch):
    monkeypatch.delenv("COMTRADE_API_KEY", raising=False)
    with pytest.raises(MissingApiKey):
        from load_bounded import require_key

        require_key()
