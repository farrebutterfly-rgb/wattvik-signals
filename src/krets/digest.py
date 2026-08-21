"""Veckosammanfattning av KRETS-signaler som markdown.

Genererar en rapport för de senaste 7 dagarna:
- nya signaler per källa
- taggfördelning
- EOL/PCN-träffar mot universe (MPN)
- price_hike-träffar mot universe (MPN)
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from .config import REPO_ROOT
from .db import get_conn


def _rows(conn, sql, params=()):
    return conn.execute(sql, params).fetchall()


def generate_digest(days: int = 7, out_dir: Path | None = None) -> Path:
    conn = get_conn()
    today = date.today()
    since = today - timedelta(days=days)
    out_dir = out_dir or REPO_ROOT / "digests"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{today.isoformat()}.md"

    # 1) signaler per källa
    per_source = _rows(
        conn,
        "SELECT source, kind, COUNT(*) FROM public_signal WHERE sig_date >= %s GROUP BY source, kind ORDER BY source, kind",
        (since,),
    )

    # 2) taggar
    per_tag = _rows(
        conn,
        """
        SELECT st.tag, COUNT(*) FROM signal_tag st
        JOIN public_signal ps ON st.sig_date = ps.sig_date AND st.source = ps.source AND st.url = ps.url
        WHERE ps.sig_date >= %s
        GROUP BY st.tag ORDER BY COUNT(*) DESC
        """,
        (since,),
    )

    # 3) PCN/EOL MPN-hits mot universe
    pcn_eol_hits = _rows(
        conn,
        """
        SELECT ps.source, ps.sig_date, st.tag, ps.mpn_hint, ps.title, ps.url
        FROM public_signal ps
        JOIN signal_tag st ON ps.sig_date = st.sig_date AND ps.source = st.source AND ps.url = st.url
        JOIN universe u ON ps.mpn_hint = u.mpn
        WHERE ps.sig_date >= %s AND st.tag IN ('pcn','eol')
        ORDER BY ps.sig_date DESC, ps.source
        """,
        (since,),
    )

    # 4) price_hike MPN-hits mot universe
    price_hike_hits = _rows(
        conn,
        """
        SELECT ps.source, ps.sig_date, ps.mpn_hint, ps.title, ps.url
        FROM public_signal ps
        JOIN signal_tag st ON ps.sig_date = st.sig_date AND ps.source = st.source AND ps.url = st.url
        JOIN universe u ON ps.mpn_hint = u.mpn
        WHERE ps.sig_date >= %s AND st.tag = 'price_hike'
        ORDER BY ps.sig_date DESC, ps.source
        """,
        (since,),
    )

    lines = [
        f"# KRETS digest {today.isoformat()}",
        "",
        f"Period: {since.isoformat()} – {today.isoformat()}",
        "",
        "## Nya signaler per källa",
        "",
        "| Källa | Kind | Antal |",
        "|-------|------|-------|",
    ]
    for source, kind, n in per_source:
        lines.append(f"| {source} | {kind or ''} | {n} |")

    lines.extend(["", "## Taggfördelning", "", "| Tagg | Antal |", "|------|-------|"])
    for tag, n in per_tag:
        lines.append(f"| {tag} | {n} |")

    lines.extend(["", "## PCN/EOL-träffar mot universe (MPN)", ""])
    if pcn_eol_hits:
        lines.append("| Källa | Datum | Tagg | MPN | Titel |")
        lines.append("|--------|-------|------|-----|-------|")
        for source, sig_date, tag, mpn, title, url in pcn_eol_hits:
            title = (title or "")[:60]
            link = f"[{title}]({url})" if url else title
            lines.append(f"| {source} | {sig_date} | {tag} | {mpn} | {link} |")
    else:
        lines.append("Inga PCN/EOL-träffar denna period.")

    lines.extend(["", "## price_hike-träffar mot universe (MPN)", ""])
    if price_hike_hits:
        lines.append("| Källa | Datum | MPN | Titel |")
        lines.append("|--------|-------|-----|-------|")
        for source, sig_date, mpn, title, url in price_hike_hits:
            title = (title or "")[:60]
            link = f"[{title}]({url})" if url else title
            lines.append(f"| {source} | {sig_date} | {mpn} | {link} |")
    else:
        lines.append("Inga price_hike-träffar denna period.")

    lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")
    conn.close()
    return out


def print_digest(days: int = 7) -> None:
    path = generate_digest(days=days)
    print(path.read_text(encoding="utf-8"))
    print(f"\nSparad till: {path}")
