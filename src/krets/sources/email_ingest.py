"""
Gemensam e-postingest för KRETS S1b.

Två lägen:
  --from-dir <dir>   läser .eml-filer från katalog (fungerar dag ett, utan IMAP)
  IMAP               olästa mejl via env: KRETS_IMAP_HOST/USER/PASS[/FOLDER]

Flöde per mejl: arkivera råmejl -> routa på avsändardomän -> parsa -> INSERT
ON CONFLICT DO NOTHING. Endast rubrik+länk+datum når public_signal; brödtext
stannar i arkivet (bevismaterial + omkörningsunderlag).
"""
from __future__ import annotations

import argparse
import email
import email.policy
import imaplib
import logging
import os
import re
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path
import sqlite3
from typing import Iterable, Optional

from ..config import REPO_ROOT
from ..db import get_conn, insert_signals
from ..signals import Signal as KretsSignal
from .email_parsers import DOMAIN_REGISTRY

log = logging.getLogger("krets.email_ingest")


def _safe_name(message_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9._@-]", "_", message_id.strip("<> \t")) or "no-id"


def _msg_year(msg: EmailMessage) -> int:
    from .email_parsers.generic import msg_date
    return msg_date(msg).year


def _fallback_id(msg: EmailMessage) -> str:
    from .email_parsers.generic import msg_date
    return f"{msg_date(msg).isoformat()}_{(msg['Subject'] or 'nosubj')[:40]}"


def archive_message(raw: bytes, msg: EmailMessage, archive_root: Path) -> tuple[Path, bool]:
    """Skriv råmejl till data/mail_archive/<YYYY>/<Message-ID>.eml.
    Returnerar (path, already_existed). Existens = redan processad -> hoppa."""
    year = str(_msg_year(msg))
    d = archive_root / year
    d.mkdir(parents=True, exist_ok=True)
    p = d / (_safe_name(msg["Message-ID"] or _fallback_id(msg)) + ".eml")
    if p.exists():
        return p, True
    p.write_bytes(raw)
    return p, False


def route(msg: EmailMessage) -> Optional[tuple[str, object]]:
    _, addr = parseaddr(msg["From"] or "")
    domain = addr.rsplit("@", 1)[-1].lower() if "@" in addr else ""
    while domain:
        hit = DOMAIN_REGISTRY.get(domain)
        if hit:
            return hit
        domain = domain.split(".", 1)[1] if "." in domain else ""
    return None


def _to_krets(s) -> KretsSignal:
    return KretsSignal(
        sig_date=s.sig_date,
        source=s.source,
        kind=s.kind,
        title=s.title,
        url=s.url,
        mpn_hint=s.mpn_hint,
        category_hint=s.category_hint,
    )


def insert_email_signals(conn, signals) -> int:
    """INSERT av e-postparser-signaler. Stödjer både psycopg (drift) och
    sqlite3 (tester/fixturer)."""
    krets_signals = [_to_krets(s) for s in signals]
    if isinstance(conn, sqlite3.Connection):
        sql = (
            "INSERT INTO public_signal (sig_date, source, kind, mpn_hint, category_hint, title, url) "
            "VALUES (?,?,?,?,?,?,?) ON CONFLICT DO NOTHING"
        )
        cur = conn.cursor()
        n = 0
        for s in krets_signals:
            cur.execute(sql, (s.sig_date.isoformat(), s.source, s.kind, s.mpn_hint, s.category_hint, s.title, s.url))
            n += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        conn.commit()
        return n
    return insert_signals(conn, krets_signals)


def iter_dir(dirpath: Path) -> Iterable[bytes]:
    for p in sorted(dirpath.glob("*.eml")):
        yield p.read_bytes()


def iter_imap() -> Iterable[bytes]:
    host = os.environ["KRETS_IMAP_HOST"]
    user = os.environ["KRETS_IMAP_USER"]
    pw = os.environ["KRETS_IMAP_PASS"]
    folder = os.environ.get("KRETS_IMAP_FOLDER", "INBOX")
    M = imaplib.IMAP4_SSL(host)
    try:
        M.login(user, pw)
        M.select(folder)
        _, data = M.search(None, "UNSEEN")
        for num in (data[0].split() if data and data[0] else []):
            _, msgdata = M.fetch(num, "(RFC822)")
            if msgdata and msgdata[0]:
                yield msgdata[0][1]  # type: ignore[misc]
    finally:
        try:
            M.logout()
        except Exception:
            pass


def ingest(raw_messages: Iterable[bytes], conn, archive_root: Path) -> dict:
    stats = {"seen": 0, "archived": 0, "skipped_dup": 0, "unrouted": 0, "signals": 0, "inserted": 0}
    for raw in raw_messages:
        stats["seen"] += 1
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        _, existed = archive_message(raw, msg, archive_root)
        if existed:
            stats["skipped_dup"] += 1
            continue
        stats["archived"] += 1
        hit = route(msg)
        if hit is None:
            stats["unrouted"] += 1
            log.info("unrouted sender, archived only: %s", msg["From"])
            continue
        source, parser = hit
        sigs = parser(msg)
        stats["signals"] += len(sigs)
        stats["inserted"] += insert_email_signals(conn, sigs)
    log.info("email ingest: %s", stats)
    return stats


def run_email_ingest(from_dir: Path | None = None, archive_root: Path | None = None) -> dict:
    archive_root = archive_root or REPO_ROOT / "data" / "mail_archive"
    conn = get_conn()
    try:
        src = iter_dir(from_dir) if from_dir else iter_imap()
        return ingest(src, conn, archive_root)
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="krets-email-ingest")
    ap.add_argument("--from-dir", type=Path, default=None)
    ap.add_argument("--archive", type=Path, default=REPO_ROOT / "data" / "mail_archive")
    a = ap.parse_args(argv)
    conn = get_conn()
    try:
        src = iter_dir(a.from_dir) if a.from_dir else iter_imap()
        stats = ingest(src, conn, a.archive)
        print(
            f"email-ingest: {stats['seen']} mejl, {stats['archived']} arkiverade, "
            f"{stats['skipped_dup']} dubbletter, {stats['unrouted']} okända, "
            f"{stats['signals']} signaler, {stats['inserted']} nya rader"
        )
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
