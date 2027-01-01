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
  PRIMARY KEY (freq, period, reporter_code, partner_code, flow_code, cmd_code),
  CONSTRAINT trade_obs_freq_check CHECK (freq IN ('A', 'M')),
  CONSTRAINT trade_obs_flow_code_check CHECK (flow_code IN ('X', 'M')),
  CONSTRAINT trade_obs_partner_code_check CHECK (partner_code >= 0),
  CONSTRAINT trade_obs_reporter_fk FOREIGN KEY (reporter_code) REFERENCES countries (code),
  CONSTRAINT trade_obs_partner_fk FOREIGN KEY (partner_code) REFERENCES countries (code),
  CONSTRAINT trade_obs_cmd_fk FOREIGN KEY (cmd_code) REFERENCES hs_codes (code)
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

DO $$
DECLARE
  bad TEXT;
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'trade_obs_freq_check' AND conrelid = 'trade_obs'::regclass
  ) THEN
    SELECT string_agg(DISTINCT freq, ', ' ORDER BY freq) INTO bad
    FROM trade_obs
    WHERE freq NOT IN ('A', 'M');
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'trade_obs.freq violates check: %', bad;
    END IF;
    ALTER TABLE trade_obs
      ADD CONSTRAINT trade_obs_freq_check CHECK (freq IN ('A', 'M'));
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'trade_obs_flow_code_check' AND conrelid = 'trade_obs'::regclass
  ) THEN
    SELECT string_agg(DISTINCT flow_code, ', ' ORDER BY flow_code) INTO bad
    FROM trade_obs
    WHERE flow_code NOT IN ('X', 'M');
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'trade_obs.flow_code violates check: %', bad;
    END IF;
    ALTER TABLE trade_obs
      ADD CONSTRAINT trade_obs_flow_code_check CHECK (flow_code IN ('X', 'M'));
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'trade_obs_partner_code_check' AND conrelid = 'trade_obs'::regclass
  ) THEN
    SELECT string_agg(DISTINCT partner_code::text, ', ' ORDER BY partner_code::text) INTO bad
    FROM trade_obs
    WHERE partner_code < 0;
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'trade_obs.partner_code violates check: %', bad;
    END IF;
    ALTER TABLE trade_obs
      ADD CONSTRAINT trade_obs_partner_code_check CHECK (partner_code >= 0);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'trade_obs_reporter_fk' AND conrelid = 'trade_obs'::regclass
  ) THEN
    SELECT string_agg(DISTINCT reporter_code::text, ', ' ORDER BY reporter_code::text) INTO bad
    FROM trade_obs t
    WHERE NOT EXISTS (SELECT 1 FROM countries c WHERE c.code = t.reporter_code);
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'trade_obs.reporter_code missing from countries: %', bad;
    END IF;
    ALTER TABLE trade_obs
      ADD CONSTRAINT trade_obs_reporter_fk FOREIGN KEY (reporter_code) REFERENCES countries (code);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'trade_obs_partner_fk' AND conrelid = 'trade_obs'::regclass
  ) THEN
    SELECT string_agg(DISTINCT partner_code::text, ', ' ORDER BY partner_code::text) INTO bad
    FROM trade_obs t
    WHERE NOT EXISTS (SELECT 1 FROM countries c WHERE c.code = t.partner_code);
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'trade_obs.partner_code missing from countries: %', bad;
    END IF;
    ALTER TABLE trade_obs
      ADD CONSTRAINT trade_obs_partner_fk FOREIGN KEY (partner_code) REFERENCES countries (code);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'trade_obs_cmd_fk' AND conrelid = 'trade_obs'::regclass
  ) THEN
    SELECT string_agg(DISTINCT cmd_code, ', ' ORDER BY cmd_code) INTO bad
    FROM trade_obs t
    WHERE NOT EXISTS (SELECT 1 FROM hs_codes h WHERE h.code = t.cmd_code);
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'trade_obs.cmd_code missing from hs_codes: %', bad;
    END IF;
    ALTER TABLE trade_obs
      ADD CONSTRAINT trade_obs_cmd_fk FOREIGN KEY (cmd_code) REFERENCES hs_codes (code);
  END IF;
END $$;
