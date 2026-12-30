CREATE TABLE IF NOT EXISTS countries (
  code INTEGER PRIMARY KEY,
  iso2 TEXT,
  iso3 TEXT,
  name TEXT NOT NULL,
  is_group BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS hs_codes (
  code TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  aggr_level INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS periods (
  kind TEXT PRIMARY KEY,
  freq TEXT NOT NULL,
  period TEXT NOT NULL,
  label TEXT NOT NULL,
  reporter_count INTEGER NOT NULL DEFAULT 0,
  UNIQUE (freq, period)
);

CREATE TABLE IF NOT EXISTS trade_obs (
  freq TEXT NOT NULL,
  period TEXT NOT NULL,
  reporter_code INTEGER NOT NULL,
  partner_code INTEGER NOT NULL,
  flow_code TEXT NOT NULL,
  cmd_code TEXT NOT NULL,
  primary_value DOUBLE PRECISION,
  qty DOUBLE PRECISION,
  net_wgt DOUBLE PRECISION,
  PRIMARY KEY (freq, period, reporter_code, partner_code, flow_code, cmd_code)
);

CREATE TABLE IF NOT EXISTS slice_index (
  freq TEXT NOT NULL,
  period TEXT NOT NULL,
  slice_key TEXT NOT NULL,
  row_count INTEGER NOT NULL,
  truncated BOOLEAN NOT NULL DEFAULT FALSE,
  fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (freq, period, slice_key)
);

CREATE INDEX IF NOT EXISTS trade_obs_map_idx
  ON trade_obs (freq, period, partner_code, flow_code, cmd_code);

CREATE INDEX IF NOT EXISTS trade_obs_reporter_idx
  ON trade_obs (freq, period, reporter_code, flow_code, cmd_code);

CREATE TABLE IF NOT EXISTS comtrade_gate (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  last_call_at TIMESTAMPTZ,
  day DATE NOT NULL,
  call_count INTEGER NOT NULL DEFAULT 0
);

INSERT INTO comtrade_gate (id, last_call_at, day, call_count)
VALUES (1, NULL, (NOW() AT TIME ZONE 'UTC')::date, 0)
ON CONFLICT (id) DO NOTHING;
