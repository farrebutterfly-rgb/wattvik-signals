"""Kompatibilitetshjälp för både psycopg (drift) och sqlite3 (tester)."""
from __future__ import annotations

import sqlite3


def ph(conn) -> str:
    """Returnera rätt placeholder för aktuell driver."""
    return "?" if isinstance(conn, sqlite3.Connection) else "%s"


def adapt_date(conn, d) -> str | object:
    """SQLite vill ha sträng; psycopg tar date-objekt."""
    if d is None:
        return None
    if isinstance(d, str):
        return d
    if isinstance(conn, sqlite3.Connection):
        return d.isoformat()
    return d
