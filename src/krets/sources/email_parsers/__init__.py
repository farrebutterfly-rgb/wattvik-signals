"""Parser-kontrakt (uppgift 00): parse(msg) -> list[Signal]. Inga IMAP-anrop här."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from email.message import EmailMessage


@dataclass(frozen=True)
class Signal:
    sig_date: date
    source: str
    kind: str                     # 'pcn' | 'eol' | 'price_notice' | 'market_letter' | 'press'
    title: str                    # ENDAST rubrik — aldrig brödtext
    url: str                      # aldrig NULL: fallback 'msgid:<Message-ID>' (PK-krav + idempotens)
    mpn_hint: str | None = None
    category_hint: str | None = None

ParserFn = Callable[[EmailMessage], "list[Signal]"]

# avsändardomän -> (källnamn, parser). Fylls av modulerna nedan vid import.
DOMAIN_REGISTRY: dict[str, tuple[str, ParserFn]] = {}

def register(source: str, domains: list[str], fn: ParserFn) -> None:
    for d in domains:
        DOMAIN_REGISTRY[d.lower()] = (source, fn)

from . import (  # noqa: F401
    infineon,
    nexperia,
    nxp,
    onsemi,
    renesas,
    stmicroelectronics,
    ti,
)
