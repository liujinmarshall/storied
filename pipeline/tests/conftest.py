import pytest

from hn import wikidata


@pytest.fixture(autouse=True)
def _no_tile_gap(monkeypatch):
    monkeypatch.setattr(wikidata, "TILE_GAP", 0)


@pytest.fixture(autouse=True)
def _no_land_fetch(monkeypatch):
    from hn import coverage
    monkeypatch.setattr(coverage, "land_points", lambda city, http=None, cache=None: [])
