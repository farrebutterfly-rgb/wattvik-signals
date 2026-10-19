"""PCN- och utgångsrapport: senaste N dagarnas pcn/eol ur public_signal som
utskrivbart HTML, ett blad per tillverkare och kategori.

Läser endast public_signal (publika källor). Aldrig external_ref eller annan
licensierad data. Ingen score, ingen sannolikhet, ingen riskgradering.
"""
from __future__ import annotations

import html
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from .db import get_conn
from .db_compat import adapt_date, ph
from .sources.registry import SOURCES

REPORT_DAYS = 30
KINDS = ("pcn", "eol")
KIND_LABEL = {"pcn": "PCN", "eol": "Utgång (EOL)"}
NO_CATEGORY = "Okategoriserad"
# Licensierade källor får aldrig förekomma, även om någon av misstag lagt dem i public_signal.
LICENSED_SOURCES = {"nexar", "octopart", "digikey", "digi-key", "mouser", "farnell", "tme"}
# Bara tillverkarkällor. Marknadsbrev och press kan få kind=eol via rubriken men är inte tillverkare.
MANUFACTURER_SOURCES = {s.name for s in SOURCES if s.kind_default == "pcn"}


@dataclass
class Notice:
    sig_date: date
    manufacturer: str
    category: str
    kind: str
    mpn: str | None
    title: str | None
    url: str | None


def _as_date(v) -> date:
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def _period_start(today: date, days: int) -> date:
    if days < 1:
        raise ValueError("Antalet dagar måste vara minst 1")
    try:
        return today - timedelta(days=days - 1)
    except OverflowError as exc:
        raise ValueError("Antalet dagar ger ett datum utanför tillåtet intervall") from exc


def _web_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return parts.scheme.lower() in {"http", "https"} and bool(parts.hostname)
    except ValueError:
        return False


def fetch_notices(conn, today: date, days: int = REPORT_DAYS) -> list[Notice]:
    since = _period_start(today, days)
    p = ph(conn)
    rows = conn.execute(
        f"""
        SELECT sig_date, source, kind, mpn_hint, category_hint, title, url
        FROM public_signal
        WHERE sig_date >= {p} AND sig_date <= {p} AND kind IN ({p}, {p})
        ORDER BY sig_date DESC, source
        """,
        (adapt_date(conn, since), adapt_date(conn, today), *KINDS),
    ).fetchall()
    return [
        Notice(
            sig_date=_as_date(r[0]),
            manufacturer=r[1].strip(),
            category=(r[4] or "").strip() or NO_CATEGORY,
            kind=r[2],
            mpn=r[3],
            title=r[5],
            url=r[6],
        )
        for r in rows
        if r[1].strip().casefold() in MANUFACTURER_SOURCES - LICENSED_SOURCES
    ]


def group_sheets(notices: list[Notice]) -> dict[tuple[str, str], list[Notice]]:
    sheets: dict[tuple[str, str], list[Notice]] = defaultdict(list)
    for n in notices:
        sheets[(n.manufacturer, n.category)].append(n)
    return dict(sorted(sheets.items(), key=lambda kv: (kv[0][0].lower(), kv[0][1].lower())))


_CSS = """
  body { margin: 0; padding: 32px; font-family: system-ui, -apple-system, sans-serif; color: #1c1917; line-height: 1.45; }
  h1 { font-size: 1.6rem; margin: 0 0 4px; }
  h2 { font-size: 1.25rem; margin: 0 0 4px; }
  .meta { color: #78716c; font-size: 0.85rem; margin-bottom: 16px; }
  .sheet + .sheet { break-before: page; page-break-before: always; padding-top: 8px; }
  table { width: 100%; border-collapse: collapse; font-size: 0.85rem; table-layout: fixed; }
  th { text-align: left; border-bottom: 1px solid #a8a29e; padding: 6px 8px 6px 0; }
  td { border-bottom: 1px solid #e7e5e4; padding: 6px 8px 6px 0; vertical-align: top; overflow-wrap: anywhere; }
  tr { break-inside: avoid; page-break-inside: avoid; }
  thead { display: table-header-group; }
  .reference { display: block; font-size: 0.75rem; }
  .mono { font-family: ui-monospace, Menlo, monospace; }
  .foot { color: #78716c; font-size: 0.75rem; margin-top: 12px; }
  @page { size: A4; margin: 14mm; }
  @media print { body { padding: 0; } a { color: inherit; text-decoration: none; } }
"""


def render_html(sheets: dict[tuple[str, str], list[Notice]], today: date, days: int = REPORT_DAYS) -> str:
    e = html.escape
    since = _period_start(today, days)
    period = f"{since.isoformat()} till {today.isoformat()}"
    out = [
        "<!DOCTYPE html>",
        '<html lang="sv">',
        '<head><meta charset="UTF-8"><title>PCN- och utgångsmeddelanden</title>',
        f"<style>{_CSS}</style></head>",
        "<body>",
    ]
    if not sheets:
        out.append('<section class="sheet"><h1>PCN- och utgångsmeddelanden</h1>')
        out.append(f'<p class="meta">{period}</p><p>Inga PCN- eller utgångsmeddelanden under perioden.</p></section>')
    for (manufacturer, category), notices in sheets.items():
        out.append('<section class="sheet">')
        out.append(f"<h1>{e(manufacturer)}</h1><h2>{e(category)}</h2>")
        out.append(f'<p class="meta">PCN- och utgångsmeddelanden {period} · {len(notices)} st</p>')
        out.append("<table><thead><tr><th>Datum</th><th>Typ</th><th>MPN</th><th>Rubrik</th></tr></thead><tbody>")
        for n in notices:
            title = e(n.title or "")
            if n.url and _web_url(n.url):
                title = f'<a href="{e(n.url)}">{title or e(n.url)}</a>'
            elif n.url:
                title = title or e(n.url)
            if n.url and n.title:
                title += f'<span class="reference">{e(n.url)}</span>'
            out.append(
                f'<tr><td class="mono">{n.sig_date.isoformat()}</td>'
                f"<td>{e(KIND_LABEL.get(n.kind, n.kind))}</td>"
                f'<td class="mono">{e(n.mpn or "")}</td><td>{title}</td></tr>'
            )
        out.append("</tbody></table>")
        out.append(f'<p class="foot">Källa: publika tillverkarmeddelanden. Genererad {today.isoformat()}. Wattvik</p>')
        out.append("</section>")
    out.append("</body></html>")
    return "\n".join(out)


def generate_report(out_dir: str | Path = "reports", days: int = REPORT_DAYS, today: date | None = None) -> Path:
    today = today or date.today()
    _period_start(today, days)
    conn = get_conn()
    try:
        sheets = group_sheets(fetch_notices(conn, today, days))
    finally:
        conn.close()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"pcn-report-{today.isoformat()}.html"
    path.write_text(render_html(sheets, today, days), encoding="utf-8")
    return path
