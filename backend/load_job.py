import threading
from datetime import datetime, timezone

from comtrade import MissingApiKey, api_key_present
from comtrade_gate import IngestBusy, ingest_lock_held
from load_bounded import run_bounded_load

MISSING_KEY_MESSAGE = (
    "The Comtrade API key is not set, so a data load cannot start. "
    "Set COMTRADE_API_KEY on the server, then try again."
)
RUNNING_MESSAGE = (
    "A data load is running. Wait for it to finish before starting another."
)
BUSY_MESSAGE = (
    "A data load is already running. This request did not start another load."
)
IDLE_MESSAGE = (
    "No data load is running. Load missing slices fetches only slices that are not stored yet."
)
FINISHED_MESSAGE = "The data load finished. Stored slices are ready to read."
FAILED_MESSAGE = "The data load failed. Stored slices were left as they were."

_lock = threading.Lock()
_state = {
    "status": "idle",
    "refresh": False,
    "message": IDLE_MESSAGE,
    "started_at": None,
    "finished_at": None,
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def reset_load_job() -> None:
    with _lock:
        _state.update(
            {
                "status": "idle",
                "refresh": False,
                "message": IDLE_MESSAGE,
                "started_at": None,
                "finished_at": None,
            }
        )


def load_status() -> dict:
    key_present = api_key_present()
    lock_held = ingest_lock_held()
    with _lock:
        state = dict(_state)
    if state["status"] == "running" or lock_held:
        state["status"] = "running"
        state["message"] = RUNNING_MESSAGE
    elif not key_present and state["status"] == "idle":
        state["message"] = MISSING_KEY_MESSAGE
    state["key_present"] = key_present
    return state


def _set_state(**fields) -> None:
    with _lock:
        _state.update(fields)


def _run(refresh: bool) -> None:
    try:
        run_bounded_load(refresh=refresh)
        _set_state(
            status="finished",
            message=FINISHED_MESSAGE,
            finished_at=_now(),
        )
    except MissingApiKey:
        _set_state(
            status="failed",
            message=MISSING_KEY_MESSAGE,
            finished_at=_now(),
        )
    except IngestBusy:
        _set_state(
            status="failed",
            message=BUSY_MESSAGE,
            finished_at=_now(),
        )
    except Exception:
        _set_state(
            status="failed",
            message=FAILED_MESSAGE,
            finished_at=_now(),
        )


def start_load(refresh: bool = False) -> dict:
    with _lock:
        if _state["status"] == "running" or ingest_lock_held():
            raise IngestBusy(BUSY_MESSAGE)
        if not api_key_present():
            _state.update(
                {
                    "status": "failed",
                    "refresh": refresh,
                    "message": MISSING_KEY_MESSAGE,
                    "started_at": None,
                    "finished_at": _now(),
                }
            )
            raise MissingApiKey(MISSING_KEY_MESSAGE)
        _state.update(
            {
                "status": "running",
                "refresh": refresh,
                "message": RUNNING_MESSAGE,
                "started_at": _now(),
                "finished_at": None,
            }
        )
    thread = threading.Thread(target=_run, args=(refresh,), daemon=True)
    thread.start()
    return load_status()
