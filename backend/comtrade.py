import time
from typing import Any

import httpx

PREVIEW = "https://comtradeapi.un.org/public/v1/preview/C/{freq}/HS"
AVAILABILITY = "https://comtradeapi.un.org/public/v1/getDA/C/{freq}/HS"
REPORTERS = "https://comtradeapi.un.org/files/v1/app/reference/Reporters.json"
PARTNERS = "https://comtradeapi.un.org/files/v1/app/reference/partnerAreas.json"
HS_LIST = "https://comtradeapi.un.org/files/v1/app/reference/HS.json"

_last_preview_at = 0.0


def _wait_preview_slot():
    global _last_preview_at
    elapsed = time.monotonic() - _last_preview_at
    if elapsed < 1.05:
        time.sleep(1.05 - elapsed)


def get_json(url: str, params: dict[str, Any] | None = None, preview: bool = False) -> dict[str, Any]:
    if preview:
        _wait_preview_slot()
    last_error = None
    for attempt in range(4):
        try:
            with httpx.Client(timeout=60.0) as client:
                response = client.get(url, params=params)
            if preview:
                global _last_preview_at
                _last_preview_at = time.monotonic()
            if response.status_code == 429:
                time.sleep(2 ** attempt)
                continue
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, dict):
                raise ValueError("Comtrade response was not an object")
            return payload
        except (httpx.HTTPError, ValueError) as exc:
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Comtrade request failed: {url} {params}") from last_error


def preview(freq: str, **params: Any) -> list[dict[str, Any]]:
    payload = get_json(PREVIEW.format(freq=freq), params=params, preview=True)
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
