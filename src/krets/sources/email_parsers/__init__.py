"""Parser-kontrakt (uppgift 00): parse(msg) -> list[Signal]. Inga IMAP-anrop här."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import date
from email.message import EmailMessage
from typing import Callable, Optional

@dataclass(frozen=True)
class Signal:
    sig_date: date
    source: str
    kind: str                     # 'pcn' | 'eol' | 'price_notice' | 'market_letter' | 'press'
    title: str                    # ENDAST rubrik — aldrig brödtext
    url: str                      # aldrig NULL: fallback 'msgid:<Message-ID>' (PK-krav + idempotens)
    mpn_hint: Optional[str] = None
    category_hint: Optional[str] = None

ParserFn = Callable[[EmailMessage], "list[Signal]"]

# avsändardomän -> (källnamn, parser). Fylls av modulerna nedan vid import.
DOMAIN_REGISTRY: dict[str, tuple[str, ParserFn]] = {}

def register(source: str, domains: list[str], fn: ParserFn) -> None:
    for d in domains:
        DOMAIN_REGISTRY[d.lower()] = (source, fn)

from . import stmicroelectronics, infineon, onsemi, nxp, ti, renesas, nexperia  # noqa: E402,F401
