import sqlite3
from datetime import date

from krets.alerts import check_and_fire

# Relativt datum: signalfönstren räknas bakåt från idag.
TODAY = date.today().isoformat()


def _conn():
    c = sqlite3.connect(":memory:")
    c.execute("""
        CREATE TABLE public_signal (
            sig_date TEXT,
            source TEXT,
            kind TEXT,
            mpn_hint TEXT,
            category_hint TEXT,
            title TEXT,
            url TEXT,
            PRIMARY KEY (sig_date, source, url)
        )
    """)
    c.execute("""
        CREATE TABLE signal_tag (
            sig_date TEXT,
            source TEXT,
            url TEXT,
            tag TEXT,
            rule_version TEXT,
            PRIMARY KEY (sig_date, source, url, tag)
        )
    """)
    c.execute("""
        CREATE TABLE universe (
            mpn TEXT PRIMARY KEY,
            category TEXT
        )
    """)
    c.execute("""
        CREATE TABLE alerts_fired (
            sig_date TEXT,
            source TEXT,
            url TEXT,
            rule TEXT,
            PRIMARY KEY (sig_date, source, url, rule)
        )
    """)
    return c


def test_pcn_eol_universe_alert():
    conn = _conn()
    conn.execute("INSERT INTO universe VALUES ('STM32H723ZGT6','MCU')")
    conn.execute(
        f"INSERT INTO public_signal VALUES ('{TODAY}','st','pcn','STM32H723ZGT6',NULL,'PCN','http://x')"
    )
    conn.execute(
        f"INSERT INTO signal_tag VALUES ('{TODAY}','st','http://x','pcn','v1')"
    )
    fired = check_and_fire(conn, since_days=7)
    assert fired["pcn_eol_universe"] == 1
    assert fired["price_hike_universe"] == 0


def test_alert_idempotent():
    conn = _conn()
    conn.execute("INSERT INTO universe VALUES ('STM32H723ZGT6','MCU')")
    conn.execute(
        f"INSERT INTO public_signal VALUES ('{TODAY}','st','pcn','STM32H723ZGT6',NULL,'PCN','http://x')"
    )
    conn.execute(
        f"INSERT INTO signal_tag VALUES ('{TODAY}','st','http://x','pcn','v1')"
    )
    check_and_fire(conn, since_days=7)
    fired = check_and_fire(conn, since_days=7)
    assert fired["pcn_eol_universe"] == 0
