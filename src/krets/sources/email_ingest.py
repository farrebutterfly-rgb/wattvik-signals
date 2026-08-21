"""
Gemensam e-postingest för KRETS S1b.

Två lägen:
  --from-dir <dir>   läser .eml-filer från katalog (fungerar dag ett, utan IMAP)
  IMAP               olästa mejl via env: KRETS_IMAP_HOST/USER/PASS[/FOLDER]

Flöde per mejl: arkivera råmejl -> routa på avsändardomän -> parsa -> INSERT
ON CONFLICT DO NOTHING. Endast rubrik+länk+datum når public_signal; brödtext
stannar i arkivet (bevismaterial + omkörningsunderlag).

Härdning:
- Retry med backoff vid IMAP-fel.
- Explicit felloggning per mejl utan att stoppa batchen.
- Konfigurerbar mark-as-read via --mark-read eller KRETS_IMAP_MARK_READ=1.
- Arkiv- och idempotensmekaniken rörs ej.
"""
from __future__ import annotations

import argparse
import email
import email.policy
import imaplib
import logging
import os
import re
import time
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
error_log = logging.getLogger("krets.email_errors")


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
        try:
            for s in krets_signals:
                cur.execute(sql, (s.sig_date.isoformat(), s.source, s.kind, s.mpn_hint, s.category_hint, s.title, s.url))
                n += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
            conn.commit()
        finally:
            cur.close()
        return n
    return insert_signals(conn, krets_signals)


def iter_dir(dirpath: Path) -> Iterable[bytes]:
    for p in sorted(dirpath.glob("*.eml")):
        yield p.read_bytes()


def _imap_connect_with_retry(max_retries: int = 3, base_delay: float = 2.0):
    host = os.environ["KRETS_IMAP_HOST"]
    user = os.environ["KRETS_IMAP_USER"]
    pw = os.environ["KRETS_IMAP_PASS"]
    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            M = imaplib.IMAP4_SSL(host)
            M.login(user, pw)
            return M
        except Exception as exc:
            last_exc = exc
            log.warning("IMAP-anslutning misslyckades (försök %d/%d): %s", attempt + 1, max_retries, exc)
            if attempt < max_retries - 1:
                time.sleep(base_delay * (2 ** attempt))
    raise last_exc or RuntimeError("Kunde inte ansluta till IMAP")


def iter_imap(mark_read: bool = False) -> Iterable[tuple[bytes, str | None]]:
    """Yields (raw_bytes, message_uid) för varje oläst mejl."""
    folder = os.environ.get("KRETS_IMAP_FOLDER", "INBOX")
    M = _imap_connect_with_retry()
    try:
        M.select(folder)
        _, data = M.search(None, "UNSEEN")
        nums = data[0].split() if data and data[0] else []
        log.info("IMAP: %d olästa mejl i %s", len(nums), folder)
        for num in nums:
            try:
                _, msgdata = M.fetch(num, "(RFC822)")
                if msgdata and msgdata[0]:
                    raw = msgdata[0][1]  # type: ignore[misc]
                    if not isinstance(raw, bytes):
                        continue
                    if mark_read:
                        try:
                            M.store(num, "+FLAGS", "\\Seen")
                        except Exception as exc:
                            log.warning("Kunde inte markera %s som läst: %s", num, exc)
                    yield (raw, num.decode() if isinstance(num, bytes) else num)
            except Exception as exc:
                uid = num.decode() if isinstance(num, bytes) else str(num)
                error_log.error("IMAP fetch-fel för meddelande %s: %s", uid, exc)
                continue
    finally:
        try:
            M.close()
        except Exception:
            pass
        try:
            M.logout()
        except Exception:
            pass


def _process_one_email(raw: bytes, conn, archive_root: Path) -> dict:
    """Processa ett mejl. Returnerar metadata; eventuella fel loggas."""
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    msg_id = msg["Message-ID"] or _fallback_id(msg)
    try:
        _, existed = archive_message(raw, msg, archive_root)
        if existed:
            return {"status": "duplicate"}
        hit = route(msg)
        if hit is None:
            log.info("unrouted sender, archived only: %s", msg["From"])
            return {"status": "unrouted"}
        source, parser = hit
        sigs = parser(msg)
        inserted = insert_email_signals(conn, sigs)
        return {"status": "parsed", "source": source, "signals": len(sigs), "inserted": inserted}
    except Exception as exc:
        error_log.error("Parser-fel för %s (%s): %s", msg_id, msg.get("From", "?"), exc)
        return {"status": "error", "error": str(exc)}


def ingest(raw_messages: Iterable[bytes | tuple[bytes, str | None]], conn, archive_root: Path) -> dict:
    stats = {"seen": 0, "archived": 0, "skipped_dup": 0, "unrouted": 0, "signals": 0, "inserted": 0, "errors": 0}
    for item in raw_messages:
        if isinstance(item, tuple):
            raw, _uid = item
        else:
            raw = item
            _uid = None
        stats["seen"] += 1
        result = _process_one_email(raw, conn, archive_root)
        if result["status"] == "duplicate":
            stats["skipped_dup"] += 1
        elif result["status"] == "unrouted":
            stats["unrouted"] += 1
            stats["archived"] += 1
        elif result["status"] == "error":
            stats["errors"] += 1
        else:
            stats["archived"] += 1
            stats["signals"] += result.get("signals", 0)
            stats["inserted"] += result.get("inserted", 0)
    log.info("email ingest: %s", stats)
    return stats


def _ensure_error_log_handler() -> None:
    if any(isinstance(h, logging.FileHandler) and "email_errors" in str(h.baseFilename) for h in error_log.handlers):
        return
    error_log.setLevel(logging.ERROR)
    fh = logging.FileHandler(REPO_ROOT / "logs" / "email_errors.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s: %(message)s"))
    error_log.addHandler(fh)


def run_email_ingest(from_dir: Path | None = None, archive_root: Path | None = None, mark_read: bool = False) -> dict:
    _ensure_error_log_handler()
    archive_root = archive_root or REPO_ROOT / "data" / "mail_archive"
    conn = get_conn()
    try:
        if from_dir:
            src = ((raw, None) for raw in iter_dir(from_dir))
        else:
            src = iter_imap(mark_read=mark_read)
        stats = ingest(src, conn, archive_root)
        # Taggning + larmstubb (aldrig UPDATE)
        from ..signal_tag import tag_all_signals
        from ..alerts import check_and_fire
        tagged = tag_all_signals(conn)
        log.info("signal_tag: %d nya taggar", tagged)
        fired = check_and_fire(conn, since_days=1)
        log.info("alerts: %s", fired)
        return stats
    finally:
        conn.close()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="krets-email-ingest")
    ap.add_argument("--from-dir", type=Path, default=None)
    ap.add_argument("--archive", type=Path, default=REPO_ROOT / "data" / "mail_archive")
    ap.add_argument("--mark-read", action="store_true", help="Markera hämtade mejl som lästa")
    a = ap.parse_args(argv)
    mark_read = a.mark_read or os.environ.get("KRETS_IMAP_MARK_READ", "").lower() in ("1", "true", "yes")
    conn = get_conn()
    try:
        stats = run_email_ingest(from_dir=a.from_dir, archive_root=a.archive, mark_read=mark_read)
        print(
            f"email-ingest: {stats['seen']} mejl, {stats['archived']} arkiverade, "
            f"{stats['skipped_dup']} dubbletter, {stats['unrouted']} okända, "
            f"{stats['signals']} signaler, {stats['inserted']} nya rader, {stats['errors']} fel"
        )
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
