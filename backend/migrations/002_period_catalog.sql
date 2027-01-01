DO $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM information_schema.columns
    WHERE table_schema = 'public'
      AND table_name = 'periods'
      AND column_name = 'kind'
  ) THEN
    CREATE TABLE periods_catalog (
      freq TEXT NOT NULL,
      period TEXT NOT NULL,
      label TEXT NOT NULL,
      reporter_count INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY (freq, period),
      CONSTRAINT periods_freq_check CHECK (freq IN ('A', 'M'))
    );

    INSERT INTO periods_catalog (freq, period, label, reporter_count)
    SELECT freq, period, label, reporter_count
    FROM periods
    ON CONFLICT (freq, period) DO UPDATE SET
      label = EXCLUDED.label,
      reporter_count = EXCLUDED.reporter_count;

    DROP TABLE periods;
    ALTER TABLE periods_catalog RENAME TO periods;
  END IF;
END $$;
