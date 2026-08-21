"""Larmstubb: loggar till alerts.log, skickar ingenting.

Två regler:
1. pcn_eol_universe: ny PCN/EOL-signal (eller tagg) där mpn_hint finns i universe.
2. price_hike_universe: price_hike-signal där mpn_hint finns i universe.

Inga mejl skickas. Tabellen alerts_fired ger idempotens och webhook-klar endpoint.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta

from .db_compat import adapt_date, ph

log = logging.getLogger("krets.alerts")

ALERT_RULES = {
    "pcn_eol_universe": "PCN/EOL-signal mot universe-MPN",
    "price_hike_universe": "price_hike-signal mot universe-MPN",
}


def _ensure_handler() -> None:
    from .config import REPO_ROOT
    if any(isinstance(h, logging.FileHandler) and "alerts" in str(h.baseFilename) for h in log.handlers):
        return
    log.setLevel(logging.INFO)
    fh = logging.FileHandler(REPO_ROOT / "logs" / "alerts.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s"))
    log.addHandler(fh)


def check_and_fire(conn, since_days: int = 1) -> dict:
    """Kolla reglerna senaste N dagarna och logga nya träffar."""
    _ensure_handler()
    since = date.today() - timedelta(days=since_days)
    date_val = adapt_date(conn, since)
    date_ph = ph(conn)
    fired = {"pcn_eol_universe": 0, "price_hike_universe": 0}

    # Regel 1: PCN/EOL + universe
    rows = conn.execute(
        f"""
        SELECT ps.sig_date, ps.source, ps.url, ps.mpn_hint, ps.title
        FROM public_signal ps
        JOIN signal_tag st ON ps.sig_date = st.sig_date
                          AND ps.source = st.source
                          AND ps.url = st.url
        JOIN universe u ON ps.mpn_hint = u.mpn
        WHERE ps.sig_date >= {date_ph}
          AND st.tag IN ('pcn', 'eol')
          AND NOT EXISTS (
              SELECT 1 FROM alerts_fired af
              WHERE af.sig_date = ps.sig_date
                AND af.source = ps.source
                AND af.url = ps.url
                AND af.rule = 'pcn_eol_universe'
          )
        """,
        (date_val,),
    ).fetchall()
    for sig_date, source, url, mpn, title in rows:
        cur = conn.cursor()
        try:
            cur.execute(
                f"""
                INSERT INTO alerts_fired (sig_date, source, url, rule)
                VALUES ({date_ph}, {date_ph}, {date_ph}, 'pcn_eol_universe')
                ON CONFLICT DO NOTHING
                """,
                (adapt_date(conn, sig_date), source, url),
            )
            if cur.rowcount and cur.rowcount > 0:
                fired["pcn_eol_universe"] += 1
                log.info(
                    "[pcn_eol_universe] %s %s mpn=%s title=%s url=%s",
                    sig_date, source, mpn, title, url,
                )
        finally:
            cur.close()

    # Regel 2: price_hike + universe
    rows = conn.execute(
        f"""
        SELECT ps.sig_date, ps.source, ps.url, ps.mpn_hint, ps.title
        FROM public_signal ps
        JOIN signal_tag st ON ps.sig_date = st.sig_date
                          AND ps.source = st.source
                          AND ps.url = st.url
        JOIN universe u ON ps.mpn_hint = u.mpn
        WHERE ps.sig_date >= {date_ph}
          AND st.tag = 'price_hike'
          AND NOT EXISTS (
              SELECT 1 FROM alerts_fired af
              WHERE af.sig_date = ps.sig_date
                AND af.source = ps.source
                AND af.url = ps.url
                AND af.rule = 'price_hike_universe'
          )
        """,
        (date_val,),
    ).fetchall()
    for sig_date, source, url, mpn, title in rows:
        cur = conn.cursor()
        try:
            cur.execute(
                f"""
                INSERT INTO alerts_fired (sig_date, source, url, rule)
                VALUES ({date_ph}, {date_ph}, {date_ph}, 'price_hike_universe')
                ON CONFLICT DO NOTHING
                """,
                (adapt_date(conn, sig_date), source, url),
            )
            if cur.rowcount and cur.rowcount > 0:
                fired["price_hike_universe"] += 1
                log.info(
                    "[price_hike_universe] %s %s mpn=%s title=%s url=%s",
                    sig_date, source, mpn, title, url,
                )
        finally:
            cur.close()

    return fired
