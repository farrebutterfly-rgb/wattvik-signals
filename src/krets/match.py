"""Träffmotor: korsreferera MPN-lista mot universe, public_signal (30d) och episode.

INGEN riskscore, INGEN sannolikhet, INGET riskbegrepp i output eller kod.
Endast fakta: MPN, vad som träffade, datum, källa, kind.
"""
from __future__ import annotations

import argparse
import csv
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .db import get_conn
from .db_compat import adapt_date, ph


@dataclass
class MatchResult:
    mpn: str
    hit_type: str  # universe | signal | episode
    sig_date: date | None = None
    source: str | None = None
    kind: str | None = None
    title: str | None = None
    url: str | None = None
    episode_id: str | None = None
    category: str | None = None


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


def _match_universe(conn, mpns: list[str]) -> list[MatchResult]:
    if not mpns:
        return []
    placeholders = ",".join([ph(conn)] * len(mpns))
    rows = conn.execute(
        f"SELECT mpn, category, grade FROM universe WHERE mpn IN ({placeholders})",
        mpns,
    ).fetchall()
    return [
        MatchResult(mpn=r[0], hit_type="universe", category=r[1])
        for r in rows
    ]


def _match_signals(conn, mpns: list[str], days: int = 30) -> list[MatchResult]:
    if not mpns:
        return []
    since = date.today() - timedelta(days=days)
    results: list[MatchResult] = []
    p = ph(conn)
    for mpn in mpns:
        rows = conn.execute(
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
        for sig_date, source, kind, title, url in rows:
            results.append(MatchResult(
                mpn=mpn,
                hit_type="signal",
                sig_date=sig_date,
                source=source,
                kind=kind,
                title=title,
                url=url,
            ))
    return results


def _pattern_to_like(pattern: str | None) -> str | None:
    if not pattern:
        return None
    return pattern.replace("*", "%").replace("?", "_")


def _match_episodes(conn, mpns: list[str]) -> list[MatchResult]:
    if not mpns:
        return []
    results: list[MatchResult] = []
    p = ph(conn)
    rows = conn.execute(
        "SELECT episode_id, mpn_pattern, category FROM episode WHERE mpn_pattern IS NOT NULL"
    ).fetchall()
    for episode_id, pattern, category in rows:
        like = _pattern_to_like(pattern)
        if not like:
            continue
        for mpn in mpns:
            if conn.execute(f"SELECT {p} LIKE {p}", (mpn, like)).fetchone()[0]:
                results.append(MatchResult(
                    mpn=mpn,
                    hit_type="episode",
                    episode_id=episode_id,
                    category=category,
                ))
    return results


def match_mpns_with_conn(conn, path: str | Path, days: int = 30) -> list[MatchResult]:
    path = Path(path)
    mpns = list(dict.fromkeys(_iter_mpns(path)))  # preserve order, dedupe
    results: list[MatchResult] = []
    results.extend(_match_universe(conn, mpns))
    results.extend(_match_signals(conn, mpns, days))
    results.extend(_match_episodes(conn, mpns))
    return results


def match_mpns(path: str | Path, days: int = 30) -> list[MatchResult]:
    conn = get_conn()
    try:
        return match_mpns_with_conn(conn, path, days)
    finally:
        conn.close()


def print_matches(path: str | Path, days: int = 30) -> None:
    results = match_mpns(path, days)
    if not results:
        print("Inga träffar.")
        return
    print(f"{'MPN':<22} {'Typ':<8} {'Datum':<12} {'Källa/episode':<30} {'Kind/tag':<15} {'Titel/kategori'}")
    print("-" * 120)
    for r in results:
        datum = str(r.sig_date or "")
        source = r.source or r.episode_id or ""
        kind = r.kind or r.category or ""
        text = r.title or ""
        print(f"{r.mpn:<22} {r.hit_type:<8} {datum:<12} {source:<30} {kind:<15} {text}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="krets-match")
    ap.add_argument("csv_path", help="CSV med minst en kolumn 'mpn'")
    ap.add_argument("--days", type=int, default=30, help="Dagar bakåt för signaler")
    args = ap.parse_args(argv)
    print_matches(args.csv_path, args.days)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
