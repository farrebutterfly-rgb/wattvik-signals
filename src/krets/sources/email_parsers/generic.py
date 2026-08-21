"""Gemensamma JESD46-heuristiker. Osäkra fält -> None. Gissa aldrig."""
from __future__ import annotations
import re
from datetime import date, datetime
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from typing import Optional
from . import Signal

_EOL_PAT   = re.compile(r"\b(EOL|end[\s-]?of[\s-]?life|discontinu\w*|obsolet\w*|last[\s-]?time[\s-]?buy|LTB)\b", re.I)
_MPN_PAT   = re.compile(r"\b([A-Z][A-Z0-9]{1,5}[0-9][A-Z0-9\-/]{2,18})\b")
_MPN_STOP  = {"PCN", "EOL", "LTB", "JESD46", "PDF", "REV", "HTTP", "HTTPS"}
_URL_PAT   = re.compile(r"https?://[^\s<>\"']+", re.I)

def detect_kind(subject: str) -> str:
    return "eol" if _EOL_PAT.search(subject) else "pcn"

def extract_mpn(subject: str) -> Optional[str]:
    for m in _MPN_PAT.finditer(subject.upper()):
        cand = m.group(1)
        if cand not in _MPN_STOP and any(c.isdigit() for c in cand):
            return cand
    return None

def msg_date(msg: EmailMessage) -> date:
    try:
        dt = parsedate_to_datetime(msg["Date"])
        return dt.date()
    except Exception:
        return datetime.utcnow().date()

def first_url_in_body(msg: EmailMessage) -> Optional[str]:
    # Endast länkextraktion — brödtexten lagras aldrig.
    try:
        body = msg.get_body(preferencelist=("plain", "html"))
        text = body.get_content() if body else ""
    except Exception:
        text = ""
    m = _URL_PAT.search(text or "")
    return m.group(0).rstrip(").,>") if m else None

def fallback_url(msg: EmailMessage) -> str:
    mid = (msg["Message-ID"] or "").strip() or f"nomsgid:{msg_date(msg).isoformat()}:{(msg['Subject'] or '')[:40]}"
    return f"msgid:{mid}"

def parse_generic(msg: EmailMessage, source: str, category_hint: Optional[str] = None) -> list[Signal]:
    subject = (msg["Subject"] or "").strip()
    if not subject:
        return []
    return [Signal(
        sig_date=msg_date(msg),
        source=source,
        kind=detect_kind(subject),
        title=subject,
        url=first_url_in_body(msg) or fallback_url(msg),
        mpn_hint=extract_mpn(subject),
        category_hint=category_hint,
    )]
