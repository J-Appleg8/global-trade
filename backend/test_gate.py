import time

import httpx
import pytest

import comtrade
from comtrade_gate import DAILY_CAP, BudgetExceeded
from db import apply_schema, get_conn
from ingest import ingest_period, load_references


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload or {"data": []}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "error",
                request=httpx.Request("GET", "https://comtradeapi.un.org/"),
                response=httpx.Response(self.status_code),
            )

    def json(self):
        return self._payload


@pytest.fixture(autouse=True)
def reset_gate():
    apply_schema()
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE comtrade_gate
            SET last_call_at = NULL,
                day = (NOW() AT TIME ZONE 'UTC')::date,
                call_count = 0
            WHERE id = 1
            """
        )
    yield
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE comtrade_gate
            SET last_call_at = NULL,
                day = (NOW() AT TIME ZONE 'UTC')::date,
                call_count = 0
            WHERE id = 1
            """
        )


def gate_count() -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT call_count FROM comtrade_gate WHERE id = 1").fetchone()
    return row["call_count"]


def test_gate_waits_between_calls(monkeypatch):
    calls = []

    def fake_get(url, params=None, headers=None):
        calls.append(url)
        return FakeResponse(payload={"data": [{"ok": True}]})

    monkeypatch.setattr(comtrade, "_http_get", fake_get)
    started = time.monotonic()
    comtrade.get_json(comtrade.PREVIEW.format(freq="A"))
    comtrade.get_json(comtrade.AVAILABILITY.format(freq="A"))
    elapsed = time.monotonic() - started
    assert len(calls) == 2
    assert elapsed >= 1.05
    assert gate_count() == 2


def test_gate_refuses_calls_when_daily_budget_is_spent(monkeypatch):
    called = {"n": 0}

    def fake_get(url, params=None, headers=None):
        called["n"] += 1
        return FakeResponse()

    monkeypatch.setattr(comtrade, "_http_get", fake_get)
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE comtrade_gate
            SET call_count = %s, day = (NOW() AT TIME ZONE 'UTC')::date
            WHERE id = 1
            """,
            (DAILY_CAP,),
        )
    with pytest.raises(BudgetExceeded):
        comtrade.get_json(comtrade.REPORTERS)
    assert called["n"] == 0
    assert gate_count() == DAILY_CAP


def test_gate_counts_retries(monkeypatch):
    responses = [FakeResponse(status_code=429), FakeResponse(payload={"data": []})]

    def fake_get(url, params=None, headers=None):
        return responses.pop(0)

    monkeypatch.setattr(comtrade, "_http_get", fake_get)
    comtrade.get_json(comtrade.PREVIEW.format(freq="M"))
    assert gate_count() == 2


def test_ingest_skips_stored_slices(monkeypatch):
    preview_calls = []
    availability_calls = []

    def fake_preview(*args, **kwargs):
        preview_calls.append((args, kwargs))
        return []

    def fake_availability(*args, **kwargs):
        availability_calls.append((args, kwargs))
        return []

    monkeypatch.setattr("ingest.preview", fake_preview)
    monkeypatch.setattr("ingest.availability", fake_availability)
    monkeypatch.setattr("ingest.get_json", lambda url: {"results": []})

    with get_conn() as conn:
        load_references(conn, refresh=False)
        ingest_period(
            conn,
            {
                "kind": "prior_year",
                "freq": "A",
                "period": "2025",
                "label": "Prior year (2025)",
            },
            refresh=False,
        )
    assert preview_calls == []
    assert availability_calls == []
