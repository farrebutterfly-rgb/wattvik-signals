"""Framtida PCN/EOL-parser för tillverkarutskick via e-post.

När kompisen registrerat signals@<domän> på de sju tillverkarnas PCN-utskick
kommer denna modul att:

1. Läsa dedikerad inkorg (IMAP/MS Graph/motsvarande, konfigurerat via env).
2. Parsa inkommande PCN/EOL-notiser från STMicro, Infineon, onsemi, NXP, TI,
   Renesas och Nexperia.
3. Extrahera rubrik + länk + datum (+ eventuellt PCN-PDF-arkiv).
4. Skriva till samma `public_signal`-tabell med kind='pcn'/'eol' och
   source='<tillverkare>'.

Ingen implementation förrän bekräftelserna ligger i licenses/.
"""
from __future__ import annotations

from datetime import date

from ..signals import Signal


def parse_email_pcn(raw_email: bytes, source: str, today: date) -> list[Signal]:
    """Platshållare. Returnerar tom lista tills parsern byggs."""
    return []
