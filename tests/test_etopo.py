from urllib.error import URLError

import pytest

from pipeline.core import fetch
from pipeline.sources import etopo


def test_etopo_switches_servers_and_preserves_provenance(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setattr(fetch, "RETRIES", 1)
    calls = []

    def download(url, path, *args):
        calls.append(url)
        if url.startswith(etopo.NOAA):
            raise URLError("Network is unreachable")
        path.write_bytes(b"csv")
        return "digest", 3

    monkeypatch.setattr(fetch, "_fetch_to", download)
    source = etopo.Etopo()
    source.fetch()
    expected = [etopo.url_for(box, etopo.MARINE_INSTITUTE) for box in etopo.BOXES.values()]
    assert calls == [etopo.url_for(etopo.BOXES["metro"]), *expected]
    manifest = fetch.read_manifest(source.id)
    assert {item["url"] for item in manifest.values()} == set(expected)

    calls.clear()
    source.fetch()
    assert not calls
    source.fetch(force=True)
    assert calls == [etopo.url_for(etopo.BOXES["metro"]), *expected]


def test_etopo_both_servers_unavailable(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "RAW", tmp_path)
    monkeypatch.setattr(fetch, "RETRIES", 1)

    def unavailable(url, *args):
        raise URLError(url)

    monkeypatch.setattr(fetch, "_fetch_to", unavailable)
    with pytest.raises(URLError, match="erddap.marine.ie"):
        etopo.Etopo().fetch()
    assert not fetch.read_manifest("etopo")
