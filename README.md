# Global trade map

Proof of concept world map of merchandise trade. The home page is a world map. You can switch to country-to-country totals, change the heatmap, filter by prior month or prior year, and hover a country for import and export totals.

Stack: FastAPI, React, Postgres. Trade figures come from the free UN Comtrade preview API. The app does not use an API key.

## Run

Postgres must be listening on `127.0.0.1:5432` with database `global_trade`, user `trade`, password `trade`.

```bash
./scripts/run.sh
```

Open `http://127.0.0.1:8000`.

Manual steps:

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cd frontend && npm install && npm run build && cd ..
cd backend && ../.venv/bin/python ingest.py
../.venv/bin/uvicorn app:app --host 0.0.0.0 --port 8000
```

Ingest talks to Comtrade preview at one call per second. A full load takes several minutes.

## What is stored

- Country and HS chapter names
- World totals by reporter for the prior calendar month and prior calendar year
- HS chapter values used for the top product heatmaps
- Net weight for a small HS6 bulk-product basket used as export volume
- Partner totals, fetched on first country-to-country click and then cached

## Preview limits

Preview stops at 500 rows. A wide HS6 extract is incomplete, so this proof of concept does not store HS6 product matrices. Calendar prior-month coverage can be thin because Comtrade publication lags. Missing reporters stay gray on the map.

Source: UN Comtrade.
