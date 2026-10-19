"""G0-måttet: mått, frysning av facit och att framtida signaler aldrig läcker in."""
from datetime import date, timedelta
from pathlib import Path

import pytest

from krets.g0 import G0Params, facit_sha256, g0_measure, replay, verify_facit_frozen

ROOT = Path(__file__).resolve().parents[1]
FACIT = ROOT / "data" / "episodes_seed.json"
LOCK = ROOT / "data" / "facit.sha256"

# Testvärden, inte Farres beslut.
P = G0Params(min_lead_days=30, max_lead_days=180, min_hits_for_lead=3, max_alarm_share=0.2)
PERIOD = (date(2020, 1, 1), date(2026, 12, 31))


def ep(i, onset, cat="MCU"):
    return {"episode_id": f"e{i}", "category": cat, "onset_date": onset}


def eps_10():
    # 10 episoder i olika kategorier, så att larmandelen hålls låg
    return [ep(i, f"2022-0{i % 9 + 1}-15", cat=f"K{i}") for i in range(10)]


# --- parametrarna ------------------------------------------------------------

def test_parametrarna_har_inga_standardvarden():
    with pytest.raises(TypeError):
        G0Params()


@pytest.mark.parametrize("kw", [
    {"min_lead_days": 200, "max_lead_days": 180},
    {"min_lead_days": -1},
    {"min_hits_for_lead": 0},
    {"max_alarm_share": 1.5},
])
def test_orimliga_parametrar_avvisas(kw):
    base = {"min_lead_days": 30, "max_lead_days": 180, "min_hits_for_lead": 3, "max_alarm_share": 0.2}
    with pytest.raises(ValueError):
        G0Params(**(base | kw))


# --- måttet ------------------------------------------------------------------

def test_traff_inom_fonstret_och_tidigaste_larmet_raknas():
    onset = date(2022, 6, 1)
    alarms = [("MCU", onset - timedelta(days=d)) for d in (10, 60, 120, 400)]
    r = g0_measure([ep(1, "2022-06-01")], alarms, P, PERIOD)
    assert r.leads == {"e1": 120}  # 10 för sent, 400 för tidigt


def test_fel_kategori_ar_ingen_traff():
    r = g0_measure([ep(1, "2022-06-01")], [("DRAM", date(2022, 3, 1))], P, PERIOD)
    assert r.hits == 0 and r.unfollowed_alarms == 1


def test_episod_utan_startdatum_stannar_i_namnaren():
    eps = [ep(1, "2022-06-01"), ep(2, None)]
    r = g0_measure(eps, [("MCU", date(2022, 3, 1))], P, PERIOD)
    assert (r.hits, r.episodes, r.hit_rate) == (1, 2, 0.5)


def test_15_procent_kraver_5_av_29():
    eps = [ep(i, "2022-06-01", cat=f"K{i}") for i in range(29)]
    alarm = lambda i: (f"K{i}", date(2022, 5, 1))  # 31 dagar före start
    assert not g0_measure(eps, [alarm(i) for i in range(4)], P, PERIOD).hit_ok
    assert g0_measure(eps, [alarm(i) for i in range(5)], P, PERIOD).hit_ok


def test_forvarning_kraver_median_90_och_minst_tre_traffar():
    eps = eps_10()
    def alarms(leads):
        return [(e["category"], date.fromisoformat(e["onset_date"]) - timedelta(days=d))
                for e, d in zip(eps, leads)]
    assert g0_measure(eps, alarms([100, 100]), P, PERIOD).lead_ok is False      # bara två
    assert g0_measure(eps, alarms([100, 100, 40]), P, PERIOD).lead_ok is True   # median 100
    assert g0_measure(eps, alarms([100, 40, 40]), P, PERIOD).lead_ok is False   # median 40


def test_larm_pa_allt_klarar_inte_g0():
    """Utan falsklarmsgräns vore G0 trivialt: larm varje dag i varje kategori."""
    eps = eps_10()
    days = [PERIOD[0] + timedelta(days=i) for i in range((PERIOD[1] - PERIOD[0]).days + 1)]
    alarms = [(e["category"], d) for e in eps for d in days]
    r = g0_measure(eps, alarms, P, PERIOD)
    assert r.hit_rate == 1.0 and r.alarm_share == 1.0
    assert not r.alarm_ok and not r.passed


def test_larm_utanfor_perioden_raknas_inte():
    r = g0_measure([ep(1, "2022-06-01")], [("MCU", date(2022, 3, 1))], P,
                   (date(2022, 4, 1), date(2022, 12, 31)))
    assert r.hits == 0 and r.total_alarms == 0


# --- framtida signaler påverkar aldrig ett larm ------------------------------

def _rule(visible, day):
    """Godtycklig regel som larmar på allt den ser, för att läckage ska synas."""
    return {s["category_hint"] for s in visible}


def test_senare_signaler_paverkar_aldrig_ett_larm():
    days = [date(2021, 1, 1) + timedelta(weeks=w) for w in range(52)]
    past = [{"sig_date": date(2021, 3, 1), "category_hint": "MCU"}]
    base = replay(past, days, _rule)
    for cut in days:
        future = [
            {"sig_date": cut + timedelta(days=k), "category_hint": f"X{k}"} for k in (1, 7, 365)
        ]
        with_future = replay(past + future, days, _rule)
        assert [a for a in with_future if a[1] <= cut] == [a for a in base if a[1] <= cut]


def test_regeln_ser_bara_signaler_till_och_med_dagen():
    seen = {}
    def spy(visible, day):
        seen[day] = [s["sig_date"] for s in visible]
        return []
    sigs = [{"sig_date": date(2021, 1, d)} for d in (1, 5, 10)] + [{"sig_date": None}]
    replay(sigs, [date(2021, 1, 5)], spy)
    assert seen == {date(2021, 1, 5): [date(2021, 1, 1), date(2021, 1, 5)]}


# --- frysningen av facit -----------------------------------------------------

def test_andrat_facit_stoppar_korningen(tmp_path):
    facit, lock = tmp_path / "facit.json", tmp_path / "facit.sha256"
    facit.write_text('[{"episode_id": "a"}]', encoding="utf-8")
    lock.write_text(facit_sha256(facit) + "  facit.json\n", encoding="utf-8")
    verify_facit_frozen(facit, lock)
    facit.write_text('[{"episode_id": "b"}]', encoding="utf-8")
    with pytest.raises(RuntimeError, match="ändrats"):
        verify_facit_frozen(facit, lock)


def test_ofryst_facit_stoppar_korningen(tmp_path):
    facit = tmp_path / "facit.json"
    facit.write_text("[]", encoding="utf-8")
    with pytest.raises(RuntimeError, match="inte fryst"):
        verify_facit_frozen(facit, tmp_path / "saknas.sha256")


@pytest.mark.skipif(not LOCK.exists(), reason="Facit är inte fryst än (data/facit.sha256 saknas)")
def test_repots_facit_ar_oforandrat_sedan_frysningen():
    verify_facit_frozen(FACIT, LOCK)
