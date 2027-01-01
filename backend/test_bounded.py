import os

import pytest

import comtrade
from comtrade import MissingApiKey
from db import apply_schema, get_conn
from load_bounded import (
    BOUNDED_PERIODS,
    planned_slices,
    require_key,
    store_availability,
    store_keyed_slice,
)


def ensure_countries(conn, codes):
    added = []
    for code in codes:
        row = conn.execute("SELECT 1 FROM countries WHERE code = %s", (code,)).fetchone()
        if row:
            continue
        conn.execute(
            "INSERT INTO countries (code, name, is_group) VALUES (%s, %s, FALSE)",
            (code, f"Test {code}"),
        )
        added.append(code)
    return added


def drop_countries(conn, codes):
    if not codes:
        return
    conn.execute("DELETE FROM stored_reporters WHERE reporter_code = ANY(%s)", (list(codes),))
    conn.execute("DELETE FROM countries WHERE code = ANY(%s)", (list(codes),))


def test_require_key_stops_when_missing(monkeypatch):
    monkeypatch.delenv("COMTRADE_API_KEY", raising=False)
    with pytest.raises(MissingApiKey):
        require_key()


def test_keyed_csv_refuses_missing_key_before_http(monkeypatch):
    monkeypatch.delenv("COMTRADE_API_KEY", raising=False)
    called = {"n": 0}

    def fake_stream(*args, **kwargs):
        called["n"] += 1
        raise AssertionError("live HTTP should not run")

    monkeypatch.setattr(comtrade, "_http_stream", fake_stream)
    with pytest.raises(MissingApiKey):
        list(comtrade.iter_keyed_csv("A", period="2025", cmdCode="TOTAL"))
    assert called["n"] == 0


def test_planned_slices_stay_inside_priority_items():
    keys = planned_slices()
    joined = " ".join(keys)
    assert "A:2025:total_world_X" in keys
    assert "M:202509:total_world_M" in keys
    assert "A:2025:partners_842_X" in keys
    assert "A:2025:partners_156_M" in keys
    assert "A:2025:volume_270900" in keys
    assert "M:202509:volume_271111" in keys
    assert "partners_842_X" not in "".join(k for k in keys if k.startswith("M:"))
    assert "AG6" not in joined
    assert {spec["period"] for spec in BOUNDED_PERIODS} == {"2025", "202509"}


class FakeClient:
    def close(self):
        return None


class FakeStream:
    def __init__(self, text: str):
        self.status_code = 200
        self._text = text

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self):
        return None

    def iter_lines(self):
        yield from self._text.splitlines()


def test_keyed_query_pins_classic_aggregates_and_large_page(monkeypatch):
    monkeypatch.setenv("COMTRADE_API_KEY", "test-key")
    seen = {}

    def fake_stream(url, params=None, headers=None):
        seen["params"] = params
        seen["header_present"] = bool(headers and headers.get("Ocp-Apim-Subscription-Key"))
        body = "freqCode,period,reporterCode,partnerCode,flowCode,cmdCode,primaryValue,customsCode,motCode,partner2Code\nA,2025,1,0,X,TOTAL,1,C00,0,0\nA,2025,2,0,X,TOTAL,2,C01,0,0\n"
        return FakeClient(), FakeStream(body)

    monkeypatch.setattr(comtrade, "_http_stream", fake_stream)
    rows = list(comtrade.iter_keyed_csv("A", period="2025", cmdCode="TOTAL"))
    assert seen["params"]["customsCode"] == "C00"
    assert seen["params"]["motCode"] == "0"
    assert seen["params"]["partner2Code"] == "0"
    assert seen["params"]["breakdownMode"] == "classic"
    assert seen["params"]["maxRecords"] == 100000
    assert seen["header_present"] is True
    assert len(rows) == 1
    assert rows[0]["reporterCode"] == "1"


def test_full_page_splits_by_reporter(monkeypatch):
    monkeypatch.setattr("load_bounded.KEYED_PAGE_SIZE", 2)
    calls = []

    def fake_iter(freq, counter=None, **params):
        calls.append(params.get("reporterCode"))
        if params.get("reporterCode") is None:
            if counter is not None:
                counter["raw"] = 2
            yield {"freqCode": "A", "period": "2099", "reporterCode": "1", "partnerCode": "0", "flowCode": "X", "cmdCode": "TOTAL", "primaryValue": "1"}
            yield {"freqCode": "A", "period": "2099", "reporterCode": "2", "partnerCode": "0", "flowCode": "X", "cmdCode": "TOTAL", "primaryValue": "1"}
            return
        if counter is not None:
            counter["raw"] = 1
        yield {
            "freqCode": "A",
            "period": "2099",
            "reporterCode": str(params["reporterCode"]),
            "partnerCode": "0",
            "flowCode": "X",
            "cmdCode": "TOTAL",
            "primaryValue": "9",
        }

    monkeypatch.setattr("load_bounded.iter_keyed_csv", fake_iter)
    apply_schema()
    with get_conn() as conn:
        conn.execute("DELETE FROM trade_obs WHERE period = '2099'")
        conn.execute("DELETE FROM slice_index WHERE slice_key = 'test_page_split'")
        conn.execute("DELETE FROM periods WHERE freq = 'A' AND period = '2099'")
        added = ensure_countries(conn, [1, 2, 11, 12])
        stored = store_keyed_slice(
            conn,
            "A",
            "2099",
            "test_page_split",
            True,
            reporter_codes=[11, 12],
            cmdCode="TOTAL",
            flowCode="X",
            partnerCode=0,
        )
        status = conn.execute(
            "SELECT row_count, truncated FROM slice_index WHERE slice_key = 'test_page_split'"
        ).fetchone()
        conn.execute("DELETE FROM trade_obs WHERE period = '2099'")
        conn.execute("DELETE FROM slice_index WHERE slice_key = 'test_page_split'")
        conn.execute("DELETE FROM periods WHERE freq = 'A' AND period = '2099'")
        from ingest import refresh_store_summaries
        refresh_store_summaries(conn)
        drop_countries(conn, added)
    assert calls == [None, 11, 12]
    assert stored == 2
    assert status["truncated"] is False


def test_keyed_slice_over_500_is_not_truncated(monkeypatch):
    def fake_iter(freq, counter=None, **params):
        if counter is not None:
            counter["raw"] = 600
        for reporter in range(1, 601):
            yield {
                "freqCode": "A",
                "period": "2098",
                "reporterCode": str(reporter),
                "partnerCode": "0",
                "flowCode": "X",
                "cmdCode": "TOTAL",
                "primaryValue": "3",
            }

    monkeypatch.setattr("load_bounded.iter_keyed_csv", fake_iter)
    apply_schema()
    with get_conn() as conn:
        conn.execute("DELETE FROM trade_obs WHERE period = '2098'")
        conn.execute("DELETE FROM slice_index WHERE slice_key = 'test_not_truncated'")
        conn.execute("DELETE FROM periods WHERE freq = 'A' AND period = '2098'")
        added = ensure_countries(conn, range(1, 601))
        store_keyed_slice(
            conn,
            "A",
            "2098",
            "test_not_truncated",
            True,
            cmdCode="TOTAL",
            flowCode="X",
            partnerCode=0,
        )
        status = conn.execute(
            "SELECT row_count, truncated FROM slice_index WHERE slice_key = 'test_not_truncated'"
        ).fetchone()
        conn.execute("DELETE FROM trade_obs WHERE period = '2098'")
        conn.execute("DELETE FROM slice_index WHERE slice_key = 'test_not_truncated'")
        conn.execute("DELETE FROM periods WHERE freq = 'A' AND period = '2098'")
        from ingest import refresh_store_summaries
        refresh_store_summaries(conn)
        drop_countries(conn, added)
    assert status["row_count"] == 600
    assert status["truncated"] is False


def test_availability_commit_is_visible_before_later_slices(monkeypatch):
    monkeypatch.setattr(
        "load_bounded.availability",
        lambda freq, period: [{"reporterCode": 1}, {"reporterCode": 2}],
    )
    apply_schema()
    from db import connect

    with get_conn() as conn:
        conn.execute("DELETE FROM periods WHERE freq = 'A' AND period = '2097'")
        reporters = store_availability(
            conn,
            {"kind": "test_commit", "freq": "A", "period": "2097", "label": "Test"},
            refresh=True,
        )
        other = connect()
        try:
            row = other.execute(
                "SELECT reporter_count FROM periods WHERE freq = 'A' AND period = '2097'"
            ).fetchone()
        finally:
            other.close()
        conn.execute("DELETE FROM periods WHERE freq = 'A' AND period = '2097'")
    assert reporters == [1, 2]
    assert row["reporter_count"] == 2


def test_store_keyed_slice_pages_into_postgres(monkeypatch):
    apply_schema()
    rows = [
        {
            "freqCode": "A",
            "period": "2025",
            "reporterCode": "999001",
            "partnerCode": "0",
            "flowCode": "X",
            "cmdCode": "TOTAL",
            "primaryValue": "1",
            "qty": None,
            "netWgt": None,
        }
    ]

    def fake_iter(freq, **params):
        assert freq == "A"
        yield from rows

    monkeypatch.setattr("load_bounded.iter_keyed_csv", fake_iter)
    with get_conn() as conn:
        added = ensure_countries(conn, [999001])
        conn.execute(
            "DELETE FROM slice_index WHERE freq = 'A' AND period = '2025' AND slice_key = 'test_total_world_X'"
        )
        stored = store_keyed_slice(
            conn,
            "A",
            "2025",
            "test_total_world_X",
            False,
            cmdCode="TOTAL",
            flowCode="X",
            partnerCode=0,
        )
        again = store_keyed_slice(
            conn,
            "A",
            "2025",
            "test_total_world_X",
            False,
            cmdCode="TOTAL",
            flowCode="X",
            partnerCode=0,
        )
        conn.execute(
            "DELETE FROM trade_obs WHERE freq = 'A' AND period = '2025' AND reporter_code = 999001 AND partner_code = 0 AND flow_code = 'X' AND cmd_code = 'TOTAL'"
        )
        conn.execute(
            "DELETE FROM slice_index WHERE freq = 'A' AND period = '2025' AND slice_key = 'test_total_world_X'"
        )
        from ingest import refresh_store_summaries
        refresh_store_summaries(conn)
        drop_countries(conn, added)
    assert stored == 1
    assert again == 1
