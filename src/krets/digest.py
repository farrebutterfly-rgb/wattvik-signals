"""Veckosammanfattning av KRETS-signaler som markdown.

Genererar en rapport för de senaste 7 dagarna:
- nya signaler per källa
- EOL/PCN-träffar mot universe (MPN-match)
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

    # 2) MPN-hits mot universe för pcn/eol
    hits = _rows(
        conn,
        """
        SELECT ps.source, ps.sig_date, ps.kind, ps.mpn_hint, ps.title, ps.url
        FROM public_signal ps
        JOIN universe u ON ps.mpn_hint = u.mpn
        WHERE ps.sig_date >= %s AND ps.kind IN ('pcn','eol')
        ORDER BY ps.sig_date DESC, ps.source
        """,
        (since,),
    )

    # 3) kategorihits mot universe (om mpn inte matchade men category_hint gjorde det)
    cat_hits = _rows(
        conn,
        """
        SELECT ps.source, ps.sig_date, ps.kind, ps.category_hint, ps.title, ps.url
        FROM public_signal ps
        JOIN universe u ON ps.category_hint = u.category
        WHERE ps.sig_date >= %s AND ps.kind IN ('pcn','eol')
          AND (ps.mpn_hint IS NULL OR ps.mpn_hint NOT IN (SELECT mpn FROM universe))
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

    lines.extend(["", "## PCN/EOL-träffar mot universe (MPN)", ""])
    if hits:
        lines.append("| Källa | Datum | Kind | MPN | Titel |")
        lines.append("|--------|-------|------|-----|-------|")
        for source, sig_date, kind, mpn, title, url in hits:
            title = (title or "")[:60]
            link = f"[{title}]({url})" if url else title
            lines.append(f"| {source} | {sig_date} | {kind} | {mpn} | {link} |")
    else:
        lines.append("Inga MPN-träffar denna period.")

    lines.extend(["", "## PCN/EOL-träffar mot universe (kategori)", ""])
    if cat_hits:
        lines.append("| Källa | Datum | Kind | Kategori | Titel |")
        lines.append("|--------|-------|------|----------|-------|")
        for source, sig_date, kind, cat, title, url in cat_hits:
            title = (title or "")[:60]
            link = f"[{title}]({url})" if url else title
            lines.append(f"| {source} | {sig_date} | {kind} | {cat} | {link} |")
    else:
        lines.append("Inga kategoriträffar denna period.")

    lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")
    conn.close()
    return out


def print_digest(days: int = 7) -> None:
    path = generate_digest(days=days)
    print(path.read_text(encoding="utf-8"))
    print(f"\nSparad till: {path}")
