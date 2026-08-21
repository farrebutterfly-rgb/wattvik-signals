"""Källregister. En licensfil per källa finns i licenses/ med datum,
skapad INNAN källan togs i bruk (se respektive fil).

Parkerade källor (enabled=False) dokumenterade 2026-08-21:
- ST:        ingen publik PCN-lista (notiser via myST-konto); st.com ej nåbar.
- Infineon:  endast policy-sida publik; PCN-detaljer kräver konto.
- onsemi:    HTTP 403 (WAF) på publika PCN-sidan vid hämtning.
- NXP:       ePCN-lista kräver konto; enskilda PCN-dok publika men ingen lista.
- TI:        PCN-lista bakom myTI-dashboard; endast FAQ publik.
- Renesas:   ingen publik PCN-lista hittad (enskilda dok publika).
- Nexperia:  PCN-sidan svarar med JS-challenge (bot-skydd) — ej maskinläsbar.
- IBS:       HTTP 403 (WAF) på /resources/news/ och /resources/blog/.
Parkerade källor anropas ALDRIG av ingest.
"""
from __future__ import annotations

from .base import SourceDef

SOURCES: list[SourceDef] = [
    # --- Tillverkare: PCN/EOL ---
    SourceDef("vishay", "pcn", "html", "https://vishay.com/en/quality/pcn-search", "vishay",
              archive_pcn=True),
    SourceDef("stmicroelectronics", "pcn", "html", "https://www.st.com/", "rss",
              enabled=False, note="Ingen publik PCN-lista; kräver myST-konto."),
    SourceDef("infineon", "pcn", "html", "https://www.infineon.com/quality/quality-management/product-change-notification", "rss",
              enabled=False, note="Endast policy-sida publik; PCN-detaljer kräver konto."),
    SourceDef("onsemi", "pcn", "html", "https://www.onsemi.com/support/pcn", "rss",
              enabled=False, note="HTTP 403 (WAF) vid hämtning 2026-08-21."),
    SourceDef("nxp", "pcn", "html", "https://www.nxp.com/", "rss",
              enabled=False, note="ePCN-lista kräver konto; ingen publik lista."),
    SourceDef("ti", "pcn", "html", "https://www.ti.com/quality-reliability/quality/product-change-notification.html", "rss",
              enabled=False, note="PCN-lista bakom myTI-dashboard."),
    SourceDef("renesas", "pcn", "html", "https://www.renesas.com/", "rss",
              enabled=False, note="Ingen publik PCN-lista hittad 2026-08-21."),
    SourceDef("nexperia", "pcn", "html", "https://www.nexperia.com/support/pcn", "rss",
              enabled=False, note="JS-challenge (bot-skydd) 2026-08-21."),
    # --- Distributörer: marknadsbrev (rubrik+länk+datum, ingen artikeltext) ---
    SourceDef("j2sourcing", "market_letter", "rss", "https://j2sourcing.com/feed/", "rss"),
    SourceDef("fusion_greensheet", "market_letter", "rss", "https://info.fusionww.com/blog/rss.xml", "rss"),
    SourceDef("astute", "market_letter", "rss", "https://www.astute.global/feed/", "rss"),
    SourceDef("globx", "market_letter", "html", "https://globx.eu/blog/", "globx",
              enabled=False, note="HTML-sidan laddar men artikellistan är JS-renderad; 0 poster extraherad 2026-08-21."),
    SourceDef("ibs", "market_letter", "html", "https://www.ibselectronics.com/resources/news/", "rss",
              enabled=False, note="HTTP 403 (WAF) vid hämtning 2026-08-21."),
    # --- Branschorgan/analys: pressreleaser ---
    SourceDef("ecia", "press", "rss", "https://www.ecianow.org/category/press-release/feed/", "rss"),
    SourceDef("trendforce", "press", "html", "https://www.trendforce.com/presscenter/news", "trendforce"),
]


def active_sources(only: list[str] | None = None) -> list[SourceDef]:
    srcs = [s for s in SOURCES if s.enabled]
    if only:
        wanted = set(only)
        srcs = [s for s in srcs if s.name in wanted]
    return srcs
