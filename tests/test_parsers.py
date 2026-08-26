"""Parsertester mot sparade fixtures (ingen nätverksåtkomst)."""
from datetime import date

from krets.sources.parsers import (
    parse_globx,
    parse_rss,
    parse_trendforce,
    parse_vishay_pcn,
)

TODAY = date(2026, 8, 21)


def test_rss_j2_ger_rubrik_lank_datum(fixtures_dir):
    signals = parse_rss((fixtures_dir / "j2.xml").read_text(), "j2sourcing", "market_letter", TODAY)
    assert len(signals) >= 1
    for s in signals:
        assert s.source == "j2sourcing"
        assert s.title and s.url
        assert s.url.startswith("http")
        assert isinstance(s.sig_date, date)


def test_rss_ecia_pressreleaser(fixtures_dir):
    signals = parse_rss((fixtures_dir / "ecia.xml").read_text(), "ecia", "press", TODAY)
    assert len(signals) >= 3
    assert all(s.kind in ("press", "price_notice", "eol") for s in signals)


def test_rss_fusion_och_astute(fixtures_dir):
    for name, fname in (("fusion_greensheet", "fusion.xml"), ("astute", "astute.xml")):
        signals = parse_rss((fixtures_dir / fname).read_text(), name, "market_letter", TODAY)
        assert len(signals) >= 1, f"{name} gav inga signaler"
        assert all(s.title and s.url for s in signals)


def test_vishay_pcn_lista(fixtures_dir):
    signals = parse_vishay_pcn((fixtures_dir / "vishay.html").read_text(), "vishay", "pcn", TODAY)
    assert len(signals) >= 5
    for s in signals:
        assert s.mpn_hint and s.mpn_hint.startswith("PCN-")
        assert s.url and "pcn-doc" in s.url
    # datum ska parsas ur cellen (format Jan-12-2018), inte alltid dagens datum
    assert any(s.sig_date != TODAY for s in signals)


def test_trendforce_presslista(fixtures_dir):
    signals = parse_trendforce((fixtures_dir / "trendforce.html").read_text(), "trendforce", "press", TODAY)
    assert len(signals) >= 3
    for s in signals:
        assert s.url and "presscenter/news/" in s.url
        assert isinstance(s.sig_date, date)


def test_globx_blogglista(fixtures_dir):
    signals = parse_globx((fixtures_dir / "globx.html").read_text(), "globx", "market_letter", TODAY)
    for s in signals:
        assert s.url and "/blog/" in s.url
        assert len(s.title) >= 10


def test_tomt_innehall_ger_tom_lista_inte_krash():
    assert parse_rss("<rss><channel></channel></rss>", "x", "press", TODAY) == []
    assert parse_vishay_pcn("<html></html>", "x", "pcn", TODAY) == []
    assert parse_trendforce("<html></html>", "x", "press", TODAY) == []
    assert parse_globx("<html></html>", "x", "market_letter", TODAY) == []
