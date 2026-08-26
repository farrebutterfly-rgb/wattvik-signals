"""BOM-rapport: CSV in → HTML + markdown ut.

Ingen score, ingen sannolikhet, ingen riskgradering, inga rekommendationer.
Endast dokumenterade observationer.
"""
from __future__ import annotations

import csv
import html
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .db import get_conn
from .db_compat import adapt_date, ph

REPORT_DAYS = 90


@dataclass
class SignalHit:
    sig_date: date
    source: str
    kind: str | None
    title: str | None
    url: str | None


@dataclass
class EpisodeHit:
    episode_id: str
    category: str | None


@dataclass
class BomRow:
    mpn: str
    signals: list[SignalHit]
    episodes: list[EpisodeHit]


def _normalize_mpn(val: str) -> str:
    return (val or "").strip().upper()


def _iter_mpns(path: Path) -> Iterable[str]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            return
        for row in reader:
            mpn = _normalize_mpn(row.get("mpn") or row.get("MPN") or "")
            if mpn:
                yield mpn


def _pattern_to_like(pattern: str | None) -> str | None:
    if not pattern:
        return None
    return pattern.replace("*", "%").replace("?", "_")


def _build_report(conn, path: str | Path, days: int = REPORT_DAYS) -> list[BomRow]:
    path = Path(path)
    mpns = list(dict.fromkeys(_iter_mpns(path)))
    since = date.today() - timedelta(days=days)
    p = ph(conn)

    rows: list[BomRow] = []
    for mpn in mpns:
        # Signalträffar (90 dagar)
        signal_rows = conn.execute(
            f"""
            SELECT sig_date, source, kind, title, url
            FROM public_signal
            WHERE sig_date >= {p}
              AND (
                mpn_hint = {p}
                OR LOWER(title) LIKE LOWER({p})
              )
            ORDER BY sig_date DESC, source
            """,
            (adapt_date(conn, since), mpn, f"%{mpn}%"),
        ).fetchall()
        signals = [
            SignalHit(sig_date=r[0], source=r[1], kind=r[2], title=r[3], url=r[4])
            for r in signal_rows
        ]

        # Episodträffar (pattern-match)
        ep_rows = conn.execute(
            "SELECT episode_id, mpn_pattern, category FROM episode WHERE mpn_pattern IS NOT NULL"
        ).fetchall()
        episodes: list[EpisodeHit] = []
        for episode_id, pattern, category in ep_rows:
            like = _pattern_to_like(pattern)
            if not like:
                continue
            if conn.execute(f"SELECT {p} LIKE {p}", (mpn, like)).fetchone()[0]:
                episodes.append(EpisodeHit(episode_id=episode_id, category=category))

        rows.append(BomRow(mpn=mpn, signals=signals, episodes=episodes))

    return rows


def _html_report(rows: list[BomRow], generated: date) -> str:
    lines: list[str] = []
    lines.append("<!DOCTYPE html>")
    lines.append('<html lang="sv">')
    lines.append("<head>")
    lines.append('  <meta charset="UTF-8">')
    lines.append('  <meta name="viewport" content="width=device-width, initial-scale=1.0">')
    lines.append('  <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">')
    lines.append("  <style>")
    lines.append("    :root { --cream: #faf6ee; --ink: #1c1917; --amber: #b45309; --muted: #78716c; }")
    lines.append("    * { box-sizing: border-box; }")
    lines.append("    body { margin: 0; padding: 48px 32px; font-family: system-ui, -apple-system, sans-serif; background: var(--cream); color: var(--ink); line-height: 1.55; }")
    lines.append("    h1 { font-family: 'Instrument Serif', Georgia, serif; font-size: 2.2rem; font-weight: 400; margin: 0 0 8px; letter-spacing: -0.02em; }")
    lines.append("    .subtitle { color: var(--muted); font-size: 0.95rem; margin-bottom: 40px; }")
    lines.append("    .row { background: #fff; border: 1px solid #e7e5e4; border-radius: 8px; margin-bottom: 24px; padding: 24px; }")
    lines.append("    .mpn { font-family: 'JetBrains Mono', monospace; font-size: 1.1rem; font-weight: 500; margin: 0 0 12px; }")
    lines.append("    .hit-label { font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.08em; color: var(--amber); font-weight: 600; margin-bottom: 8px; }")
    lines.append("    table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }")
    lines.append("    th { text-align: left; padding: 8px 12px 8px 0; border-bottom: 1px solid #e7e5e4; color: var(--muted); font-weight: 500; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.05em; }")
    lines.append("    td { padding: 10px 12px 10px 0; vertical-align: top; border-bottom: 1px solid #f5f5f4; }")
    lines.append("    td:last-child, th:last-child { padding-right: 0; }")
    lines.append("    .date { font-family: 'JetBrains Mono', monospace; font-size: 0.82rem; color: var(--muted); white-space: nowrap; }")
    lines.append("    .source { font-family: 'JetBrains Mono', monospace; font-size: 0.82rem; }")
    lines.append("    .kind { font-size: 0.8rem; color: var(--muted); }")
    lines.append("    .title { max-width: 420px; }")
    lines.append("    .title a { color: var(--ink); text-decoration: underline; text-underline-offset: 2px; }")
    lines.append("    .no-signals { color: var(--muted); font-style: italic; padding: 12px 0; }")
    lines.append("    .section { margin-top: 40px; }")
    lines.append("    .section h2 { font-family: 'Instrument Serif', Georgia, serif; font-size: 1.4rem; font-weight: 400; margin: 0 0 16px; }")
    lines.append("    .sources { margin-top: 48px; padding-top: 24px; border-top: 1px solid #e7e5e4; font-size: 0.82rem; color: var(--muted); }")
    lines.append("    .sources h3 { font-size: 0.85rem; font-weight: 600; color: var(--ink); margin: 0 0 8px; }")
    lines.append("    .footer { margin-top: 40px; padding-top: 20px; border-top: 1px solid #e7e5e4; display: flex; justify-content: space-between; align-items: center; font-size: 0.8rem; color: var(--muted); }")
    lines.append("    .badge { font-family: 'JetBrains Mono', monospace; font-size: 0.7rem; background: var(--ink); color: var(--cream); padding: 3px 8px; border-radius: 4px; letter-spacing: 0.04em; }")
    lines.append("    @media print { body { padding: 24px; } }")
    lines.append("  </style>")
    lines.append("</head>")
    lines.append("<body>")
    lines.append('  <h1>BOM-signalrapport</h1>')
    lines.append(f'  <div class="subtitle">Genererad {generated.isoformat()} &middot; Signaler sista {REPORT_DAYS} dagarna</div>')

    # Rader med träffar
    with_hits = [r for r in rows if r.signals or r.episodes]
    without_hits = [r for r in rows if not r.signals and not r.episodes]

    for r in with_hits:
        lines.append('  <div class="row">')
        lines.append(f'    <div class="mpn">{html.escape(r.mpn)}</div>')

        if r.signals:
            lines.append('    <div class="hit-label">Signaler</div>')
            lines.append('    <table>')
            lines.append('      <tr><th>Datum</th><th>Källa</th><th>Typ</th><th>Rubrik</th></tr>')
            for s in r.signals:
                title = html.escape(s.title or "")
                if s.url:
                    title = f'<a href="{html.escape(s.url)}">{title}</a>'
                lines.append(f'      <tr><td class="date">{s.sig_date.isoformat()}</td><td class="source">{html.escape(s.source)}</td><td class="kind">{html.escape(s.kind or "")}</td><td class="title">{title}</td></tr>')
            lines.append('    </table>')

        if r.episodes:
            lines.append('    <div class="hit-label" style="margin-top:16px;">Historiska episoder</div>')
            lines.append('    <table>')
            lines.append('      <tr><th>Episode</th><th>Kategori</th></tr>')
            for e in r.episodes:
                lines.append(f'      <tr><td class="source">{html.escape(e.episode_id)}</td><td class="kind">{html.escape(e.category or "")}</td></tr>')
            lines.append('    </table>')

        lines.append('  </div>')

    # Rader utan träffar
    if without_hits:
        lines.append('  <div class="section">')
        lines.append('    <h2>Inga signaler</h2>')
        lines.append('    <p style="color:var(--muted);font-size:0.9rem;">Följande MPN har inga dokumenterade signaler inom tidsfönstret.</p>')
        lines.append('    <div style="font-family:\'JetBrains Mono\',monospace;font-size:0.85rem;display:flex;flex-wrap:wrap;gap:8px;">')
        for r in without_hits:
            lines.append(f'      <span style="background:#fff;border:1px solid #e7e5e4;padding:4px 10px;border-radius:4px;">{html.escape(r.mpn)}</span>')
        lines.append('    </div>')
        lines.append('  </div>')

    # Sidfot
    lines.append('  <div class="sources">')
    lines.append('    <h3>Källförteckning</h3>')
    lines.append('    <p>Signaler inhämtas från offentliga källor: tillverkar-PCN-listor, branschpress (J2 Sourcing, Fusion Greensheet, Astute, ECIA, TrendForce) och dedikerade inkorgar. Episodbiblioteket bygger på dokumenterade händelser 2020–2026.</p>')
    lines.append('  </div>')
    lines.append('  <div class="footer">')
    lines.append(f'    <span>Genererad {generated.isoformat()}</span>')
    lines.append('    <span class="badge">PILOTRAPPORT &mdash; KRETS</span>')
    lines.append('  </div>')
    lines.append("</body>")
    lines.append("</html>")

    return "\n".join(lines)


def _markdown_report(rows: list[BomRow], generated: date) -> str:
    lines: list[str] = []
    lines.append("# BOM-signalrapport")
    lines.append("")
    lines.append(f"_Genererad {generated.isoformat()} · Signaler sista {REPORT_DAYS} dagarna_")
    lines.append("")

    with_hits = [r for r in rows if r.signals or r.episodes]
    without_hits = [r for r in rows if not r.signals and not r.episodes]

    for r in with_hits:
        lines.append(f"## {r.mpn}")
        lines.append("")

        if r.signals:
            lines.append("### Signaler")
            lines.append("")
            lines.append("| Datum | Källa | Typ | Rubrik |")
            lines.append("|-------|-------|-----|--------|")
            for s in r.signals:
                title = s.title or ""
                if s.url:
                    title = f"[{title}]({s.url})"
                lines.append(f"| {s.sig_date.isoformat()} | {s.source} | {s.kind or ''} | {title} |")
            lines.append("")

        if r.episodes:
            lines.append("### Historiska episoder")
            lines.append("")
            lines.append("| Episode | Kategori |")
            lines.append("|---------|----------|")
            for e in r.episodes:
                lines.append(f"| {e.episode_id} | {e.category or ''} |")
            lines.append("")

    if without_hits:
        lines.append("## Inga signaler")
        lines.append("")
        lines.append("Följande MPN har inga dokumenterade signaler inom tidsfönstret:")
        lines.append("")
        for r in without_hits:
            lines.append(f"- `{r.mpn}`")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("**Källförteckning:** Signaler inhämtas från offentliga källor: tillverkar-PCN-listor, branschpress (J2 Sourcing, Fusion Greensheet, Astute, ECIA, TrendForce) och dedikerade inkorgar. Episodbiblioteket bygger på dokumenterade händelser 2020–2026.")
    lines.append("")
    lines.append(f"_Genererad {generated.isoformat()} · PILOTRAPPORT — KRETS_")
    lines.append("")

    return "\n".join(lines)


def generate_report(csv_path: str | Path, out_dir: str | Path | None = None) -> tuple[Path, Path]:
    csv_path = Path(csv_path)
    out_dir = Path(out_dir) if out_dir else Path.cwd()
    out_dir.mkdir(parents=True, exist_ok=True)

    generated = date.today()
    conn = get_conn()
    try:
        rows = _build_report(conn, csv_path)
    finally:
        conn.close()

    html = _html_report(rows, generated)
    md = _markdown_report(rows, generated)

    html_path = out_dir / f"bom-report-{generated.isoformat()}.html"
    md_path = out_dir / f"bom-report-{generated.isoformat()}.md"
    html_path.write_text(html, encoding="utf-8")
    md_path.write_text(md, encoding="utf-8")

    return html_path, md_path


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="krets-bom-report")
    ap.add_argument("csv_path", help="CSV med minst en kolumn 'mpn'")
    ap.add_argument("--out-dir", default="reports", help="Utmatningskatalog (default: reports/)")
    args = ap.parse_args(argv)

    html_path, md_path = generate_report(args.csv_path, args.out_dir)
    print(f"HTML: {html_path}")
    print(f"Markdown: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
