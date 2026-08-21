"""Signalmodell + enkel klassificering. Osäkra fält sätts till None — aldrig gissat."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

# Vanliga MPN-prefix för kategorigissning är FÖRBJUDET att hitta på —
# vi extraherar bara explicita mönster ur titeln, annars None.
_MPN_RE = re.compile(
    r"\b("
    r"STM32[A-Z0-9]{2,}|"          # STMicro MCU
    r"PCN[-_][A-Z0-9][-A-Z0-9]+|"  # PCN-nummer (Vishay m.fl.)
    r"\d+N[A-Z0-9]{3,}|"           # onsemi-stil
    r"[A-Z]{2,4}\d{4,}[A-Z0-9-]*"  # generiskt MPN-likt token
    r")\b"
)

_CATEGORY_KEYWORDS = {
    "MLCC": "MLCC",
    "DRAM": "DRAM",
    "NAND": "NAND",
    "SSD": "SSD",
    "DDR5": "DRAM",
    "DDR4": "DRAM",
    "MCU": "MCU",
    "microcontroller": "MCU",
    "MOSFET": "MOSFET",
    "IGBT": "IGBT",
    "SiC": "SiC",
    "capacitor": "CAPACITOR",
    "resistor": "RESISTOR",
    "memory": "MEMORY",
    "analog": "ANALOG",
    "power": "POWER",
    "sensor": "SENSOR",
}

_EOL_WORDS = ("eol", "end of life", "end-of-life", "last time buy", "last-time-buy",
              "obsolescence", "obsolete", "discontinu")
_PRICE_WORDS = ("price increase", "price hike", "prices", "pricing", "pris")


@dataclass(frozen=True)
class Signal:
    sig_date: date
    source: str
    kind: str | None          # pcn|eol|price_notice|market_letter|press
    title: str | None
    url: str | None
    mpn_hint: str | None = None
    category_hint: str | None = None


def classify_kind(title: str | None, default: str | None) -> str | None:
    if not title:
        return default
    t = title.lower()
    if any(w in t for w in _EOL_WORDS):
        return "eol"
    if any(w in t for w in _PRICE_WORDS):
        return "price_notice"
    return default


def extract_mpn_hint(title: str | None) -> str | None:
    if not title:
        return None
    m = _MPN_RE.search(title)
    return m.group(1) if m else None


def extract_category_hint(title: str | None) -> str | None:
    if not title:
        return None
    t = title.lower()
    for kw, cat in _CATEGORY_KEYWORDS.items():
        if kw.lower() in t:
            return cat
    return None
