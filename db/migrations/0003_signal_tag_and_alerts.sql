-- Migration 0003: signal_tag + alerts_fired
-- Härledda taggar och larmstubb. Aldrig UPDATE på public_signal.

CREATE TABLE IF NOT EXISTS signal_tag (
  sig_date      date NOT NULL,
  source        text NOT NULL,
  url           text NOT NULL,
  tag           text NOT NULL,
  rule_version  text NOT NULL,
  created_at    timestamptz DEFAULT now(),
  PRIMARY KEY (sig_date, source, url, tag),
  FOREIGN KEY (sig_date, source, url) REFERENCES public_signal(sig_date, source, url)
    ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS alerts_fired (
  sig_date      date NOT NULL,
  source        text NOT NULL,
  url           text NOT NULL,
  rule          text NOT NULL,
  created_at    timestamptz DEFAULT now(),
  PRIMARY KEY (sig_date, source, url, rule),
  FOREIGN KEY (sig_date, source, url) REFERENCES public_signal(sig_date, source, url)
    ON DELETE CASCADE
);
