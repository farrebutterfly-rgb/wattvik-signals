"""Integrationstest per AKTIV källa — hämtar live och kräver att parsern
returnerar välformade signaler (tolerans: 0 poster är OK vid tillfälliga
ändringar, men svaret måste gå att hämta och parsa utan undantag).
"""
from datetime import date

import pytest

from krets.sources.base import fetch
from krets.sources.parsers import PARSERS
from krets.sources.registry import active_sources


@pytest.mark.integration
@pytest.mark.parametrize("src", active_sources(), ids=lambda s: s.name)
def test_kalla_hamtbar_och_parserbar(src):
    text = fetch(src.url)
    signals = PARSERS[src.parser](text, src.name, src.kind_default, date.today())
    assert isinstance(signals, list)
    for s in signals:
        assert s.source == src.name
        assert s.title is None or isinstance(s.title, str)
        if s.url is not None:
            assert s.url.startswith("http")
