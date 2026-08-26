-- KRETS kärnschema · BUILD-001 REV B · 2026-08-21
-- Aldrig UPDATE — endast INSERT. rfq = D3-kärnan; public_signal = D4; episode = S4-facit.

CREATE TABLE IF NOT EXISTS rfq (
  rfq_id             text  PRIMARY KEY,
  rfq_date           date  NOT NULL,
  direction          text  NOT NULL CHECK (direction IN ('IN','UT')),
  mpn                text  NOT NULL,
  manufacturer       text,
  category           text,
  qty                integer,
  unit_price         numeric(12,5),
  currency           char(3),
  lead_days          integer,
  quote_valid_until  date,
  counterparty       text,
  authorized_channel boolean,
  outcome            text,          -- OFFERT_MOTTAGEN|KOPT|FORLORAD|UTGANGEN
  won_price          numeric(12,5),
  note               text
);

CREATE TABLE IF NOT EXISTS public_signal (
  sig_date      date NOT NULL,
  source        text NOT NULL,
  kind          text,               -- pcn|eol|price_notice|market_letter|press
  mpn_hint      text,
  category_hint text,
  title         text,
  url           text,
  PRIMARY KEY (sig_date, source, url)
);

CREATE TABLE IF NOT EXISTS universe (
  mpn            text PRIMARY KEY,
  category       text,
  grade          text,
  alt_count      smallint,
  unit_floor_sek numeric,
  added_by       text,
  added_at       timestamptz,
  active         boolean DEFAULT true
);

CREATE TABLE IF NOT EXISTS episode (   -- facitbibliotek för S4
  episode_id      text PRIMARY KEY,
  mpn_pattern     text,
  category        text,
  onset_date      date,
  peak_date       date,
  price_delta_pct numeric,             -- NULL om ej dokumenterat — gissa aldrig
  source_doc      text                 -- länk/citat till publik dokumentation
);

-- Härledda taggar, aldrig UPDATE på public_signal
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

-- Larm som stubbas till logg; webhook-klart via SELECT/INSERT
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

-- Extern referensdata (licensierad, distribueras INTE)
CREATE TABLE IF NOT EXISTS external_ref (
  id              serial PRIMARY KEY,
  mpn             text NOT NULL,
  source_name     text NOT NULL,
  license_id      text NOT NULL,
  lifecycle_status text,
  eol_forecast    text,
  imported_at     timestamptz DEFAULT now(),
  raw             jsonb
);
