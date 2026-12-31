INSERT INTO periods (freq, period, label, reporter_count)
SELECT DISTINCT t.freq, t.period,
       CASE
         WHEN t.freq = 'A' THEN 'Year ' || t.period
         ELSE t.period
       END,
       0
FROM trade_obs t
ON CONFLICT (freq, period) DO NOTHING;

INSERT INTO periods (freq, period, label, reporter_count)
SELECT DISTINCT s.freq, s.period,
       CASE
         WHEN s.freq = 'A' THEN 'Year ' || s.period
         ELSE s.period
       END,
       0
FROM slice_index s
ON CONFLICT (freq, period) DO NOTHING;

DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name = 'trade_obs'
      AND column_name = 'primary_value'
      AND data_type = 'double precision'
  ) THEN
    ALTER TABLE trade_obs
      ALTER COLUMN primary_value TYPE NUMERIC USING primary_value::numeric,
      ALTER COLUMN qty TYPE NUMERIC USING qty::numeric,
      ALTER COLUMN net_wgt TYPE NUMERIC USING net_wgt::numeric;
  END IF;
END $$;

DO $$
DECLARE
  bad TEXT;
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'periods_period_format_check' AND conrelid = 'periods'::regclass
  ) THEN
    SELECT string_agg(freq || ':' || period, ', ' ORDER BY freq, period) INTO bad
    FROM periods
    WHERE NOT (
      (freq = 'A' AND period ~ '^[0-9]{4}$')
      OR (
        freq = 'M'
        AND period ~ '^[0-9]{6}$'
        AND substring(period FROM 5 FOR 2) BETWEEN '01' AND '12'
      )
    );
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'periods.period violates format check: %', bad;
    END IF;
    ALTER TABLE periods
      ADD CONSTRAINT periods_period_format_check CHECK (
        (freq = 'A' AND period ~ '^[0-9]{4}$')
        OR (
          freq = 'M'
          AND period ~ '^[0-9]{6}$'
          AND substring(period FROM 5 FOR 2) BETWEEN '01' AND '12'
        )
      );
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'periods_reporter_count_check' AND conrelid = 'periods'::regclass
  ) THEN
    ALTER TABLE periods
      ADD CONSTRAINT periods_reporter_count_check CHECK (reporter_count >= 0);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'trade_obs_period_format_check' AND conrelid = 'trade_obs'::regclass
  ) THEN
    SELECT string_agg(freq || ':' || period, ', ' ORDER BY freq, period) INTO bad
    FROM trade_obs
    WHERE NOT (
      (freq = 'A' AND period ~ '^[0-9]{4}$')
      OR (
        freq = 'M'
        AND period ~ '^[0-9]{6}$'
        AND substring(period FROM 5 FOR 2) BETWEEN '01' AND '12'
      )
    );
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'trade_obs.period violates format check: %', bad;
    END IF;
    ALTER TABLE trade_obs
      ADD CONSTRAINT trade_obs_period_format_check CHECK (
        (freq = 'A' AND period ~ '^[0-9]{4}$')
        OR (
          freq = 'M'
          AND period ~ '^[0-9]{6}$'
          AND substring(period FROM 5 FOR 2) BETWEEN '01' AND '12'
        )
      );
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'trade_obs_period_fk' AND conrelid = 'trade_obs'::regclass
  ) THEN
    SELECT string_agg(DISTINCT freq || ':' || period, ', ' ORDER BY freq || ':' || period) INTO bad
    FROM trade_obs t
    WHERE NOT EXISTS (
      SELECT 1 FROM periods p WHERE p.freq = t.freq AND p.period = t.period
    );
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'trade_obs period missing from periods: %', bad;
    END IF;
    ALTER TABLE trade_obs
      ADD CONSTRAINT trade_obs_period_fk
      FOREIGN KEY (freq, period) REFERENCES periods (freq, period);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'slice_index_period_format_check' AND conrelid = 'slice_index'::regclass
  ) THEN
    ALTER TABLE slice_index
      ADD CONSTRAINT slice_index_period_format_check CHECK (
        (freq = 'A' AND period ~ '^[0-9]{4}$')
        OR (
          freq = 'M'
          AND period ~ '^[0-9]{6}$'
          AND substring(period FROM 5 FOR 2) BETWEEN '01' AND '12'
        )
      );
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'slice_index_freq_check' AND conrelid = 'slice_index'::regclass
  ) THEN
    ALTER TABLE slice_index
      ADD CONSTRAINT slice_index_freq_check CHECK (freq IN ('A', 'M'));
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'slice_index_row_count_check' AND conrelid = 'slice_index'::regclass
  ) THEN
    ALTER TABLE slice_index
      ADD CONSTRAINT slice_index_row_count_check CHECK (row_count >= 0);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'slice_index_period_fk' AND conrelid = 'slice_index'::regclass
  ) THEN
    SELECT string_agg(DISTINCT freq || ':' || period, ', ' ORDER BY freq || ':' || period) INTO bad
    FROM slice_index s
    WHERE NOT EXISTS (
      SELECT 1 FROM periods p WHERE p.freq = s.freq AND p.period = s.period
    );
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'slice_index period missing from periods: %', bad;
    END IF;
    ALTER TABLE slice_index
      ADD CONSTRAINT slice_index_period_fk
      FOREIGN KEY (freq, period) REFERENCES periods (freq, period);
  END IF;
END $$;

CREATE INDEX IF NOT EXISTS trade_obs_cmd_idx
  ON trade_obs (cmd_code, freq, period, flow_code);

CREATE INDEX IF NOT EXISTS trade_obs_reporter_code_idx
  ON trade_obs (reporter_code);

CREATE INDEX IF NOT EXISTS hs_codes_aggr_level_idx
  ON hs_codes (aggr_level);
