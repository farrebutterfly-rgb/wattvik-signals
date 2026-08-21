-- Dashboard-views för KRETS. Read-only.
-- Körs efter schema.sql via `uv run python -m krets init-db`.

CREATE OR REPLACE VIEW v_dashboard_latest_signals AS
SELECT
  sig_date,
  source,
  kind,
  mpn_hint,
  category_hint,
  title,
  url
FROM public_signal
ORDER BY sig_date DESC, source, title
LIMIT 200;

CREATE OR REPLACE VIEW v_dashboard_signal_counts AS
SELECT
  source,
  kind,
  sig_date,
  count(*) AS n
FROM public_signal
GROUP BY source, kind, sig_date
ORDER BY sig_date DESC, source;

CREATE OR REPLACE VIEW v_dashboard_rfq AS
SELECT *
FROM rfq
ORDER BY rfq_date DESC, rfq_id DESC;

CREATE OR REPLACE VIEW v_dashboard_episodes AS
SELECT *
FROM episode
ORDER BY onset_date DESC NULLS LAST, peak_date DESC NULLS LAST;

CREATE OR REPLACE VIEW v_dashboard_source_health AS
SELECT
  source,
  max(sig_date) AS latest_signal_date,
  count(*)      AS total_signals
FROM public_signal
GROUP BY source
ORDER BY source;
