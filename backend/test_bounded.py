import os

import pytest

import comtrade
from comtrade import MissingApiKey
from db import apply_schema, get_conn
from load_bounded import BOUNDED_PERIODS, planned_slices, require_key, store_keyed_slice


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
    assert stored == 1
    assert again == 1
