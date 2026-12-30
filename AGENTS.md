# Agent rules

Workers on this repository must follow these Comtrade rules.

- Send every UN Comtrade call through `backend/comtrade.py`. That module is the only HTTP path to `comtradeapi.un.org`.
- Keep at least 1.05 seconds between calls. The shared gate applies that wait to preview, availability, reference files, and retries.
- Stay within 500 calls a day. The gate counts retries and refuses further calls when the budget is spent.
- Do not call the Comtrade API any other way. Do not use `curl`, a new script, or a raw HTTP client against those URLs.
- Do not run a second ingest while one is running.
- Ingest skips slices already recorded in `slice_index` unless `--refresh` is passed.
- The running app and tests read Postgres. Tests must not call the live Comtrade API.
- The bounded loader writes only the priority reference, availability, world-total, chapter, USA/China partner, and HS6 basket slices. Stream those rows into Postgres. Do not fall back to a preview crawl when `COMTRADE_API_KEY` is missing.
