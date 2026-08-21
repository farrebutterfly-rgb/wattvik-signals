"""Idempotenstest enligt init-promptens DoD:
två körningar samma dag = inga dubbletter i public_signal.
"""
from datetime import date

import pytest

from krets.db import insert_signals
from krets.signals import Signal


@pytest.mark.integration
def test_tva_korningar_samma_dag_inga_dubbletter(db_conn):
    db_conn.execute("DELETE FROM public_signal WHERE source = 'test-kalla'")
    signals = [
        Signal(sig_date=date(2026, 8, 21), source="test-kalla", kind="press",
               title="Testrubrik A", url="https://example.com/a"),
        Signal(sig_date=date(2026, 8, 21), source="test-kalla", kind="pcn",
               title="Testrubrik B", url="https://example.com/b"),
    ]
    first = insert_signals(db_conn, signals)
    second = insert_signals(db_conn, signals)
    assert first == 2
    assert second == 0

    n = db_conn.execute(
        "SELECT count(*) FROM public_signal WHERE source = 'test-kalla'"
    ).fetchone()[0]
    assert n == 2
    db_conn.execute("DELETE FROM public_signal WHERE source = 'test-kalla'")
