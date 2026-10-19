"""Täckningsbladet: per dag och tillverkare insamlat, saknas eller ej bevakad.

Ren funktion över körloggarnas rader (logs/krets-*.log, format ur cli.py),
ingen databas. En tillverkare är insamlad en dag om ingest loggat
"<källa>: N hämtade" den dagen. FEL eller ingen rad alls ger saknas.
Parkerade källor är ej bevakade. Senaste körningen flaggas om den är äldre
än ett dygn.

Tidsstämplarna i loggen är lokal tid utan zon. De tolkas i now:s zon, så
now ska vara zonmedveten och i maskinens lokala zon.
"""
from __future__ import annotations

import html
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

INSAMLAT = "insamlat"
SAKNAS = "saknas"
EJ_BEVAKAD = "ej bevakad"
MAX_ALDER = timedelta(days=1)

_RAD = re.compile(
    r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+ \w+ krets\.ingest: (\S+): (\d+ hämtade|FEL)"
)


@dataclass(frozen=True)
class Tackning:
    dagar: list[date]
    tillverkare: list[str]
    status: dict[tuple[date, str], str]   # (dag, tillverkare) -> status
    senaste_korning: datetime | None
    gammal: bool                          # senaste körning saknas eller äldre än ett dygn


def tackning(
    rader: Iterable[str],
    tillverkare: Iterable[tuple[str, bool]],
    now: datetime,
    dagar: int = 14,
) -> Tackning:
    """tillverkare är (namn, enabled). Visar de senaste `dagar` dagarna till och med now."""
    if dagar < 1:
        raise ValueError("dagar måste vara minst 1")
    if now.tzinfo is None:
        raise ValueError("now måste ha tidszon")
    insamlat: set[tuple[date, str]] = set()
    senaste: datetime | None = None
    for rad in rader:
        m = _RAD.match(rad)
        if not m:
            continue
        ts = datetime.fromisoformat(m[1]).replace(tzinfo=now.tzinfo)
        senaste = ts if senaste is None or ts > senaste else senaste
        if m[3] != "FEL":
            insamlat.add((ts.date(), m[2]))

    tv = list(tillverkare)
    idag = now.date()
    dag_lista = [idag - timedelta(days=i) for i in range(dagar - 1, -1, -1)]
    status = {
        (d, namn): EJ_BEVAKAD if not aktiv else INSAMLAT if (d, namn) in insamlat else SAKNAS
        for d in dag_lista
        for namn, aktiv in tv
    }
    gammal = senaste is None or now - senaste > MAX_ALDER
    return Tackning(dag_lista, [n for n, _ in tv], status, senaste, gammal)


def html_blad(t: Tackning) -> str:
    """Fristående HTML som går att skriva ut med Ctrl+P."""
    farg = {INSAMLAT: "#cfe8cf", SAKNAS: "#f4c7c3", EJ_BEVAKAD: "#e6e6e6"}
    if t.senaste_korning is None:
        flagga = '<p class="flagga">Ingen körning hittad i loggarna.</p>'
    elif t.gammal:
        flagga = (f'<p class="flagga">Senaste körning {t.senaste_korning:%Y-%m-%d %H:%M} '
                  "är äldre än ett dygn.</p>")
    else:
        flagga = f"<p>Senaste körning {t.senaste_korning:%Y-%m-%d %H:%M}.</p>"
    huvud = "".join(f"<th>{d:%m-%d}</th>" for d in t.dagar)
    kropp = "".join(
        f"<tr><th>{html.escape(n)}</th>"
        + "".join(
            f'<td style="background:{farg[s]}">{s}</td>'
            for s in (t.status[(d, n)] for d in t.dagar)
        )
        + "</tr>"
        for n in t.tillverkare
    )
    return (
        '<!doctype html><html lang="sv"><meta charset="utf-8"><title>KRETS täckning</title>'
        "<style>body{font-family:sans-serif;font-size:12px}table{border-collapse:collapse}"
        "th,td{border:1px solid #999;padding:2px 4px;text-align:center}"
        ".flagga{color:#a00;font-weight:bold}@media print{@page{size:landscape}}</style>"
        f"<h1>Täckning per dag och tillverkare</h1>{flagga}"
        f"<table><tr><th>Tillverkare</th>{huvud}</tr>{kropp}</table></html>"
    )
