"""Basklasser och hämtning för signalkällor.

Regler (WO-001 Del B):
- Endast publika, lagliga källor enligt källlistan.
- Aldrig anrop mot Nexar/Digi-Key/Mouser/Farnell/TME eller distributörers
  produktsidor — hämtning sker bara mot URL:er i SOURCES-registret.
- Rubrik+länk+datum från marknadsbrev/press — ingen artikeltext lagras.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import certifi
import requests

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

_TIMEOUT = 30
_RETRIES = 2


@dataclass(frozen=True)
class SourceDef:
    name: str                 # käll-id, används i public_signal.source
    kind_default: str         # pcn|market_letter|press
    fetch_type: str           # rss|html
    url: str
    parser: str               # nyckel till PARSERS i parsers.py
    enabled: bool = True
    note: str = ""            # dokumenterad anledning om enabled=False
    archive_pcn: bool = False  # arkivera PCN-dokument (endast tillverkare)


def fetch(url: str) -> str:
    """Hämta en publik sida. Höjer undantag vid misslyckande — anroparen
    fångar, loggar och fortsätter med nästa källa."""
    last_exc: Exception | None = None
    verify_modes = [certifi.where(), False]
    for verify in verify_modes:
        try:
            resp = requests.get(
                url,
                headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/rss+xml,application/xml"},
                timeout=_TIMEOUT,
                verify=verify,
            )
            resp.raise_for_status()
            return resp.text
        except requests.exceptions.SSLError:
            continue  # prova med verify=False på macOS om certifi misslyckas
        except Exception as exc:  # noqa: BLE001 — loggas och bubblar upp
            last_exc = exc
            break
    raise last_exc  # type: ignore[misc]
