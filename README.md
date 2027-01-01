# Global trade map

Proof of concept world map of merchandise trade. The home page is a world map. You can switch to country-to-country totals, change the heatmap, switch between the choropleth and a bar chart, drag a time scrubber across months and years, and hover a country for import and export totals. Country and product pages read the same stored preview rows.

Stack: FastAPI, React, Postgres. Trade figures come from the free UN Comtrade preview API. The app does not use an API key.

## Run

Copy `.env.example` to `.env` and set `POSTGRES_PASSWORD` and `DATABASE_URL`. `.env` is gitignored.

On a Mac, start Postgres 16 and the app with Docker Compose:

```bash
docker compose up --build
```

Open `http://127.0.0.1:8000`. Stop the stack with:

```bash
docker compose down
```

The named volume keeps Postgres data across restarts. The app waits until Postgres is healthy, builds the frontend, and serves port 8000. If `trade_obs` is empty and `COMTRADE_API_KEY` is set in the environment, the bounded loader fetches the priority slices through the shared gate. If the key is missing, Compose does not start a preview crawl. Do not put the key in the compose file.

The home page has a Trade data control. **Load missing slices** starts the same bounded loader and skips slices already stored. **Refresh stored slices** is a separate action that fetches those slices again. The control shows whether a load is idle, running, finished, or failed. A second start is refused while a load is running. If `COMTRADE_API_KEY` is missing, the control says so and does not start a load.

Without Docker, Postgres must be listening on `127.0.0.1:5432`. Set `DATABASE_URL` and the `POSTGRES_*` values from `.env`.

```bash
./scripts/run.sh
```

Open `http://127.0.0.1:8000`.

Manual steps:

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
cd frontend && npm install && npm run build && cd ..
cd backend && ../.venv/bin/python load_bounded.py
# The bounded loader needs COMTRADE_API_KEY in the environment. It streams priority slices through the shared gate.
# Keyed calls pin classic aggregates and page at 100,000 rows. A keyed slice is not truncated at 500 rows.
# Use `../.venv/bin/python load_bounded.py --refresh` only when stored slices must be fetched again.
../.venv/bin/uvicorn app:app --host 0.0.0.0 --port 8000
```

Every Comtrade call goes through the shared Postgres gate in `backend/comtrade.py`. The gate waits at least 1.05 seconds between calls, including availability, reference files, and retries, and it stops after 500 calls a day. Ingest skips slices already stored in `slice_index`. Pass `--refresh` to fetch those slices again. Do not start a second ingest while one is running. A full first load takes several minutes. Page reads stay on Postgres. The home-page load control starts `backend/load_bounded.py` through that same gate.

## What is stored

- Country and HS chapter names. `trade_obs` references those tables, and `freq`, `flow_code`, and `partner_code` are checked.
- A period catalog keyed by frequency and period. Prior month and prior year are read-time aliases for the latest stored month and year.
- Schema changes apply as numbered steps recorded in `schema_migrations`.
- World totals by reporter for the prior calendar month and prior calendar year
- HS chapter values used for the top product heatmaps
- Net weight for a small HS6 bulk-product basket used as export volume
- Partner totals already stored in Postgres
- Deficit or surplus by partner for a reporter and period
- Top trading partner for each reporter that has partner rows
- Country pages with import and export totals, top partners, and top HS chapters
- Product pages with top reporters for a stored HS code
- A stored-period comparison when both the prior month and prior year have rows
- Dedicated product and trend endpoints for HS breakdowns and stored-period series

## Preview limits

Preview stops at 500 rows. A wide HS6 extract is incomplete, so this proof of concept does not store HS6 product matrices. Calendar prior-month coverage can be thin because Comtrade publication lags. Missing reporters stay gray on the map. The time scrubber includes months and years around the stored periods. A period with no stored rows is labeled missing and does not raise an error. Partner TOTAL rows are stored for reporters that have TOTAL slices. HS partner rows are not stored. A missing partner slice is labeled on the balance and top-partner views. Only Switzerland has reporter totals in both stored periods. A month and a year are different lengths, so the comparison is not a like-for-like annual rate.

Source: UN Comtrade.
