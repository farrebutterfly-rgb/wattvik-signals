"""Uppgift 2 — episodbibliotek: seed-laddning, validering, NULL-respekt."""
import json

import pytest

from krets.episodes import load_seed, seed_episodes

EP = {
    "episode_id": "test-episod-1",
    "mpn_pattern": "STM32*",
    "category": "MCU",
    "onset_date": "2021-01-01",
    "peak_date": None,
    "price_delta_pct": None,
    "source_doc": "https://example.com/kalla",
}


def _write(tmp_path, episodes):
    p = tmp_path / "seed.json"
    p.write_text(json.dumps(episodes), encoding="utf-8")
    return p


def test_giltig_seed_laddas(tmp_path):
    eps = load_seed(_write(tmp_path, [EP]))
    assert eps[0]["episode_id"] == "test-episod-1"


def test_obligatoriska_falt_kravs(tmp_path):
    with pytest.raises(ValueError, match="saknar"):
        load_seed(_write(tmp_path, [{"episode_id": "x"}]))


def test_ogiltigt_datum_avvisas(tmp_path):
    with pytest.raises(ValueError):
        load_seed(_write(tmp_path, [dict(EP, onset_date="q1 2021")]))


def test_price_delta_maste_vara_tal_eller_null(tmp_path):
    with pytest.raises(ValueError, match="price_delta_pct"):
        load_seed(_write(tmp_path, [dict(EP, price_delta_pct="dubbelt")]))


@pytest.mark.integration
def test_seed_idempotent(tmp_path, db_conn):
    db_conn.execute("DELETE FROM episode WHERE episode_id = 'test-episod-1'")
    path = _write(tmp_path, [EP])
    res = seed_episodes(db_conn, path, allow_prod=True)
    assert (res["inserted"], res["unchanged"]) == (1, 0)
    res = seed_episodes(db_conn, path, allow_prod=True)
    assert (res["inserted"], res["unchanged"]) == (0, 1)
