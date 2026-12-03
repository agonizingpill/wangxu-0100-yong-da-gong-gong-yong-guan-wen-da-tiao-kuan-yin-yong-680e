ALTER TABLE jobs ADD COLUMN not_before timestamptz NOT NULL DEFAULT now();
