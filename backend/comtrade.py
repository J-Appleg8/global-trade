from typing import Any
from urllib.parse import urlparse

import httpx

from comtrade_gate import acquire_call_slot, release_call_slot

PREVIEW = "https://comtradeapi.un.org/public/v1/preview/C/{freq}/HS"
AVAILABILITY = "https://comtradeapi.un.org/public/v1/getDA/C/{freq}/HS"
REPORTERS = "https://comtradeapi.un.org/files/v1/app/reference/Reporters.json"
PARTNERS = "https://comtradeapi.un.org/files/v1/app/reference/partnerAreas.json"
HS_LIST = "https://comtradeapi.un.org/files/v1/app/reference/HS.json"
COMTRADE_HOST = "comtradeapi.un.org"


def _http_get(url: str, params: dict[str, Any] | None = None) -> httpx.Response:
    with httpx.Client(timeout=60.0) as client:
        return client.get(url, params=params)


def get_json(url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    host = urlparse(url).hostname
    if host != COMTRADE_HOST:
        raise ValueError(f"Comtrade gate refused host {host}")
    last_error = None
    for attempt in range(4):
        acquire_call_slot()
        try:
            response = _http_get(url, params=params)
            if response.status_code == 429:
                last_error = RuntimeError("Comtrade returned HTTP 429")
                continue
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError("Comtrade response was not an object")
            return payload
        except (httpx.HTTPError, ValueError) as exc:
            last_error = exc
        finally:
            release_call_slot()
        if attempt < 3:
            continue
    raise RuntimeError(f"Comtrade request failed: {url} {params}") from last_error


def preview(freq: str, **params: Any) -> list[dict[str, Any]]:
    payload = get_json(PREVIEW.format(freq=freq), params=params)
    rows = payload.get("data") or []
    if not isinstance(rows, list):
        return []
    return rows


def availability(freq: str, period: str) -> list[dict[str, Any]]:
    payload = get_json(AVAILABILITY.format(freq=freq), params={"period": period})
    rows = payload.get("data") or []
    if not isinstance(rows, list):
        return []
    return rows


def parse_obs(row: dict[str, Any]) -> tuple | None:
    try:
        freq = str(row["freqCode"])
        period = str(row["period"])
        reporter = int(row["reporterCode"])
        partner = int(row["partnerCode"])
        flow = str(row["flowCode"])
        cmd = str(row["cmdCode"])
    except (KeyError, TypeError, ValueError):
        return None
    if flow not in {"X", "M"}:
        return None
    value = row.get("primaryValue")
    qty = row.get("qty")
    net_wgt = row.get("netWgt")
    return (
        freq,
        period,
        reporter,
        partner,
        flow,
        cmd,
        float(value) if value is not None else None,
        float(qty) if qty is not None else None,
        float(net_wgt) if net_wgt is not None else None,
    )
