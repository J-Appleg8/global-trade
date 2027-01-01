ALTER TABLE trade_obs
  ADD COLUMN IF NOT EXISTS classification_code TEXT;
