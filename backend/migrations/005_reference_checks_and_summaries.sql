DO $$
DECLARE
  bad TEXT;
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'hs_codes_aggr_level_check' AND conrelid = 'hs_codes'::regclass
  ) THEN
    SELECT string_agg(DISTINCT aggr_level::text, ', ' ORDER BY aggr_level::text) INTO bad
    FROM hs_codes
    WHERE aggr_level NOT IN (0, 2, 4, 6);
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'hs_codes.aggr_level violates check: %', bad;
    END IF;
    ALTER TABLE hs_codes
      ADD CONSTRAINT hs_codes_aggr_level_check CHECK (aggr_level IN (0, 2, 4, 6));
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'countries_iso2_length_check' AND conrelid = 'countries'::regclass
  ) THEN
    SELECT string_agg(DISTINCT iso2, ', ' ORDER BY iso2) INTO bad
    FROM countries
    WHERE iso2 IS NOT NULL AND char_length(iso2) <> 2;
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'countries.iso2 violates length check: %', bad;
    END IF;
    ALTER TABLE countries
      ADD CONSTRAINT countries_iso2_length_check
      CHECK (iso2 IS NULL OR char_length(iso2) = 2);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'countries_iso3_length_check' AND conrelid = 'countries'::regclass
  ) THEN
    SELECT string_agg(DISTINCT iso3, ', ' ORDER BY iso3) INTO bad
    FROM countries
    WHERE iso3 IS NOT NULL AND char_length(iso3) <> 3;
    IF bad IS NOT NULL THEN
      RAISE EXCEPTION 'countries.iso3 violates length check: %', bad;
    END IF;
    ALTER TABLE countries
      ADD CONSTRAINT countries_iso3_length_check
      CHECK (iso3 IS NULL OR char_length(iso3) = 3);
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS stored_reporters (
  reporter_code INTEGER PRIMARY KEY REFERENCES countries (code)
);

CREATE TABLE IF NOT EXISTS stored_hs_codes (
  cmd_code TEXT PRIMARY KEY REFERENCES hs_codes (code),
  row_count INTEGER NOT NULL DEFAULT 0 CHECK (row_count >= 0)
);

INSERT INTO stored_reporters (reporter_code)
SELECT DISTINCT reporter_code
FROM trade_obs
ON CONFLICT (reporter_code) DO NOTHING;

INSERT INTO stored_hs_codes (cmd_code, row_count)
SELECT cmd_code, COUNT(*)::integer
FROM trade_obs
WHERE cmd_code <> 'TOTAL'
GROUP BY cmd_code
ON CONFLICT (cmd_code) DO UPDATE SET
  row_count = EXCLUDED.row_count;
