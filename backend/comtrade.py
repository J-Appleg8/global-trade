import csv
import os
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlparse

import httpx

from comtrade_gate import acquire_call_slot, release_call_slot

PREVIEW = "https://comtradeapi.un.org/public/v1/preview/C/{freq}/HS"
AVAILABILITY = "https://comtradeapi.un.org/public/v1/getDA/C/{freq}/HS"
KEYED_DATA = "https://comtradeapi.un.org/data/v1/get/C/{freq}/HS"
REPORTERS = "https://comtradeapi.un.org/files/v1/app/reference/Reporters.json"
PARTNERS = "https://comtradeapi.un.org/files/v1/app/reference/partnerAreas.json"
HS_LIST = "https://comtradeapi.un.org/files/v1/app/reference/HS.json"
COMTRADE_HOST = "comtradeapi.un.org"
KEYED_PAGE_SIZE = 100_000
CLASSIC_PARAMS = {
    "customsCode": "C00",
    "motCode": "0",
    "partner2Code": "0",
    "breakdownMode": "classic",
}


class MissingApiKey(RuntimeError):
    pass


def api_key_present() -> bool:
    return bool(os.environ.get("COMTRADE_API_KEY"))


def _api_key() -> str:
    key = os.environ.get("COMTRADE_API_KEY") or ""
    if not key:
        raise MissingApiKey("COMTRADE_API_KEY is missing")
    return key


def _http_get(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    with httpx.Client(timeout=60.0) as client:
        return client.get(url, params=params, headers=headers)


def _http_stream(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
):
    client = httpx.Client(timeout=60.0)
    stream = client.stream("GET", url, params=params, headers=headers)
    return client, stream


def get_json(
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    host = urlparse(url).hostname
    if host != COMTRADE_HOST:
        raise ValueError(f"Comtrade gate refused host {host}")
    last_error = None
    for attempt in range(4):
        acquire_call_slot()
        try:
            response = _http_get(url, params=params, headers=headers)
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


def classic_row(row: dict[str, Any]) -> bool:
    customs = row.get("customsCode")
    mot = row.get("motCode")
    partner2 = row.get("partner2Code")
    if customs not in (None, "", "C00"):
        return False
    if mot not in (None, "", "0"):
        return False
    if partner2 not in (None, "", "0"):
        return False
    return True


def iter_keyed_csv(
    freq: str,
    counter: dict[str, int] | None = None,
    **params: Any,
) -> Iterator[dict[str, str]]:
    query = dict(CLASSIC_PARAMS)
    query.update(params)
    query["maxRecords"] = KEYED_PAGE_SIZE
    query["format"] = "csv"
    url = KEYED_DATA.format(freq=freq)
    host = urlparse(url).hostname
    if host != COMTRADE_HOST:
        raise ValueError(f"Comtrade gate refused host {host}")
    headers = {"Ocp-Apim-Subscription-Key": _api_key()}
    last_error = None
    for attempt in range(4):
        acquire_call_slot()
        client = None
        try:
            client, stream_cm = _http_stream(url, params=query, headers=headers)
            with stream_cm as response:
                if response.status_code == 429:
                    last_error = RuntimeError("Comtrade returned HTTP 429")
                    continue
                response.raise_for_status()
                reader = csv.DictReader(response.iter_lines())
                raw = 0
                for row in reader:
                    raw += 1
                    if classic_row(row):
                        yield row
                if counter is not None:
                    counter["raw"] = raw
                return
        except (httpx.HTTPError, ValueError, csv.Error) as exc:
            last_error = exc
        finally:
            if client is not None:
                client.close()
            release_call_slot()
        if attempt < 3:
            continue
    raise RuntimeError(f"Comtrade request failed: {url}") from last_error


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
    classification = row.get("classificationCode")
    if classification == "":
        classification = None
    return (
        freq,
        period,
        reporter,
        partner,
        flow,
        cmd,
        _optional_float(value),
        _optional_float(qty),
        _optional_float(net_wgt),
        None if classification is None else str(classification),
    )


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return float(value)
