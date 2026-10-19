"""G0-måttet för backtesten mot facit (S3 mot S4).

Rena funktioner, ingen databas. Kravet ur MVP: minst 15 % träff eller
90 dagars förvarning mot facit. De fyra parametrarna ur planen
(nattskift 2026-10-02) är Farres val och har därför inga standardvärden.
Planens förslag var 30, 180, 3 och 0.20, inte beslutade.

Facit fryses genom att dess sha256 skrivs i data/facit.sha256. Därefter
stoppar verify_facit_frozen varje körning om facit ändrats.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from statistics import median

G0_HIT_RATE = 0.15      # ur MVP-målet
G0_MEDIAN_LEAD_DAYS = 90  # ur MVP-målet

Alarm = tuple[str, date]  # (kategori, larmdag)


@dataclass(frozen=True)
class G0Params:
    min_lead_days: int        # larm minst så här många dagar före start
    max_lead_days: int        # och högst så här många
    min_hits_for_lead: int    # förvarningen räknas först med så många träffar
    max_alarm_share: float    # högsta andel kategorimånader i larmläge

    def __post_init__(self):
        if not 0 <= self.min_lead_days <= self.max_lead_days:
            raise ValueError("Kräver 0 <= min_lead_days <= max_lead_days")
        if self.min_hits_for_lead < 1:
            raise ValueError("min_hits_for_lead måste vara minst 1")
        if not 0 <= self.max_alarm_share <= 1:
            raise ValueError("max_alarm_share måste ligga mellan 0 och 1")


@dataclass(frozen=True)
class G0Result:
    episodes: int
    hits: int
    hit_rate: float
    leads: dict[str, int]          # episode_id -> förvarning i dagar, bara träffar
    median_lead_days: float | None
    alarm_share: float
    unfollowed_alarms: int         # larm som inte följdes av någon episod
    total_alarms: int
    hit_ok: bool
    lead_ok: bool
    alarm_ok: bool
    passed: bool


def _months(start: date, end: date) -> list[tuple[int, int]]:
    y, m, out = start.year, start.month, []
    while (y, m) <= (end.year, end.month):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def g0_measure(
    episodes: list[dict],
    alarms: Iterable[Alarm],
    params: G0Params,
    period: tuple[date, date],
) -> G0Result:
    """Räkna G0 för givna larm mot facit.

    Nämnaren är alla episoder, även de utan startdatum (de kan aldrig bli
    träff). Kategorier jämförs exakt; mappningen mellan facit och modellens
    kategorier hör till facit, inte hit. Larm utanför perioden räknas inte.
    """
    start, end = period
    alarms = sorted({(c, d) for c, d in alarms if start <= d <= end}, key=lambda a: a[1])
    lo, hi = params.min_lead_days, params.max_lead_days

    onsets = [
        (ep["episode_id"], ep["category"], date.fromisoformat(str(ep["onset_date"])))
        for ep in episodes if ep.get("onset_date") is not None
    ]
    leads: dict[str, int] = {}
    for eid, cat, onset in onsets:
        window = [(onset - d).days for c, d in alarms
                  if c == cat and lo <= (onset - d).days <= hi]
        if window:
            leads[eid] = max(window)  # tidigaste larmet i fönstret

    unfollowed = sum(
        1 for c, d in alarms
        if not any(ec == c and lo <= (o - d).days <= hi for _, ec, o in onsets)
    )

    categories = {ep["category"] for ep in episodes} | {c for c, _ in alarms}
    months = _months(start, end)
    alarmed = {(c, d.year, d.month) for c, d in alarms}
    cat_months = len(categories) * len(months)
    alarm_share = len(alarmed) / cat_months if cat_months else 0.0

    n, hits = len(episodes), len(leads)
    hit_rate = hits / n if n else 0.0
    med = median(leads.values()) if leads else None
    hit_ok = n > 0 and hit_rate >= G0_HIT_RATE
    lead_ok = hits >= params.min_hits_for_lead and med is not None and med >= G0_MEDIAN_LEAD_DAYS
    alarm_ok = alarm_share <= params.max_alarm_share
    return G0Result(
        episodes=n, hits=hits, hit_rate=hit_rate, leads=leads, median_lead_days=med,
        alarm_share=alarm_share, unfollowed_alarms=unfollowed, total_alarms=len(alarms),
        hit_ok=hit_ok, lead_ok=lead_ok, alarm_ok=alarm_ok,
        passed=(hit_ok or lead_ok) and alarm_ok,
    )


def replay(
    signals: Iterable[dict],
    days: Iterable[date],
    rule: Callable[[list[dict], date], Iterable[str]],
) -> list[Alarm]:
    """Spela om dag för dag. Regeln ser bara signaler med sig_date <= dagen.

    rule(synliga_signaler, dag) returnerar de kategorier som larmar den dagen.
    Signaler utan sig_date släpps aldrig in.
    """
    signals = sorted((s for s in signals if s.get("sig_date") is not None), key=lambda s: s["sig_date"])
    out: list[Alarm] = []
    for day in sorted(days):
        visible = [s for s in signals if s["sig_date"] <= day]
        out.extend((c, day) for c in rule(visible, day))
    return out


def facit_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_facit_frozen(facit: str | Path, lock: str | Path) -> str:
    """Stoppa körningen om facit inte är fryst eller har ändrats efter frysningen."""
    lock = Path(lock)
    if not lock.exists():
        raise RuntimeError(f"Facit är inte fryst: {lock} saknas")
    frozen = lock.read_text(encoding="utf-8").split()[0]
    actual = facit_sha256(facit)
    if actual != frozen:
        raise RuntimeError(f"Facit har ändrats efter frysningen ({actual} != {frozen})")
    return actual
