from urllib.error import HTTPError, URLError
from zipfile import BadZipFile

import pytest

from pipeline.core.fetch import UnexpectedContentError
from pipeline.sources.fr_transit_frequency import FrenchTransitFrequency
from scripts import refresh_monthly as monthly


def test_outage_blocks_dependent_builders():
    rebuild, retained = monthly.plan(monthly.BUILDERS, {"fr_hazards"})
    assert {"cities.json", "infrastructure.json", "trade.json"} <= set(retained)
    assert {"world", "electricity", "catalog", "trust"} <= set(rebuild)


@pytest.fixture
def outage(tmp_path, monkeypatch):
    def fetch(names, force):
        if names == ["fr_electricity"]:
            raise URLError("offline")

    monkeypatch.setattr(monthly, "cmd_fetch", fetch)
    monkeypatch.setattr(monthly, "WEB_DATA", tmp_path)
    monkeypatch.setattr(monthly, "PARTIAL", tmp_path / "marker")
    monkeypatch.setenv("GITHUB_ENV", str(tmp_path / "env"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.setenv("CATALOG_SOURCE_IDS", "")
    (tmp_path / "world.json").write_text('{"grid": {}, "projection": {}, "insets": []}')
    (tmp_path / "electricity.json").write_text("published")
    return ["fr_electricity", "fr_brownfields"], {
        name: monthly.BUILDERS[name] for name in ("electricity", "brownfields", "catalog")
    }


def test_outage_preserves_files_and_provenance(outage, tmp_path, monkeypatch):
    processed, built = [], []
    monkeypatch.setattr(monthly, "cmd_process", processed.extend)
    monkeypatch.setattr(monthly, "cmd_build", lambda names, force: built.extend(names))
    monthly.refresh(*outage)
    assert processed == ["fr_brownfields"]
    assert built == ["brownfields", "catalog"]
    assert monthly.os.environ["CATALOG_SOURCE_IDS"] == "fr_brownfields"
    assert (tmp_path / "electricity.json").read_text() == "published"
    assert "electricity.json" in (tmp_path / "summary").read_text()
    assert monthly.PARTIAL.exists()


def test_missing_output_is_fatal(outage, tmp_path):
    (tmp_path / "electricity.json").unlink()
    with pytest.raises(RuntimeError, match="Missing published"):
        monthly.refresh(*outage)


def test_layout_change_is_fatal(outage, tmp_path, monkeypatch):
    monkeypatch.setattr(monthly, "cmd_process", lambda names: None)
    monkeypatch.setattr(monthly, "cmd_build", lambda names, force: (tmp_path / "world.json").write_text(
        '{"grid": {"cols": 1}, "projection": {}, "insets": []}'))
    with pytest.raises(RuntimeError, match="layout change"):
        monthly.refresh(*outage)


@pytest.mark.parametrize("sid,error", [
    ("fr_electricity", ValueError("schema")),
    ("etopo", PermissionError("disk")),
    ("fr_insee_stats", BadZipFile("invalid archive")),
    ("fr_migration", UnexpectedContentError("wrong header")),
])
def test_other_errors_propagate(monkeypatch, sid, error):
    def fail(names, force):
        raise error
    monkeypatch.setattr(monthly, "cmd_fetch", fail)
    with pytest.raises(type(error)):
        monthly.refresh([sid], monthly.BUILDERS)


def test_transit_archive_is_restricted_to_matching_resource(tmp_path, monkeypatch):
    source = FrenchTransitFrequency()
    page = tmp_path / "page"
    host = "https://transport-data-gouv-fr-resource-history-prod.cellar-c2.services.clever-cloud.com"
    archive = f"{host}/83634/83634.20261230.061939.037938.zip"

    def download(url, name, **opts):
        assert opts["require_public"]
        if url == "publisher":
            raise HTTPError(url, 403, "Forbidden", {}, None)
        if name.endswith(".html"):
            return page
        assert name == "gtfs_83634.zip" and opts["expect_binary"]
        return url

    monkeypatch.setattr(source, "download", download)
    page.write_text(f'href="{host}/123/123.20261230.zip" href="https://example.org/83634/83634.1.zip"')
    with pytest.raises(HTTPError):
        source.download_feed(83634, "publisher", False)
    page.write_text(f'href="{archive}"')
    assert source.download_feed(83634, "publisher", False) == archive


@pytest.mark.parametrize("sid", monthly.BY_ID)
def test_each_source_can_fail_independently(sid, tmp_path, monkeypatch):
    def fetch(names, force):
        if names == [sid]:
            raise BrokenPipeError(32, "Broken pipe")

    processed, built = [], []
    monkeypatch.setattr(monthly, "cmd_fetch", fetch)
    monkeypatch.setattr(monthly, "cmd_process", processed.extend)
    monkeypatch.setattr(monthly, "cmd_build", lambda names, force: built.extend(names))
    monkeypatch.setattr(monthly, "PARTIAL", tmp_path / "interim" / "marker")
    monkeypatch.setenv("CATALOG_SOURCE_IDS", "")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))
    monkeypatch.delenv("GITHUB_ENV", raising=False)
    monthly.refresh(list(monthly.BY_ID), monthly.BUILDERS)
    assert sid not in processed
    assert sid not in monthly.os.environ["CATALOG_SOURCE_IDS"].split(",")
    assert {"catalog", "trust"} <= set(built)
    assert monthly.PARTIAL.exists()
    note = (tmp_path / "summary").read_text()
    assert sid in note
    if sid == "fr_migration":
        assert "time_dimension" not in built and "functional_geographies" not in built
        assert all(name in note for name in ("time.json", "living_basins.json", "employment_zones.json"))
    if sid == "etopo":
        assert "world" not in built and "election_2027" in built
        assert "world.json" in note and "_world" not in note


def test_required_transit_feed_preserves_network_error(monkeypatch):
    source = FrenchTransitFrequency()
    monkeypatch.setattr(source, "resources", lambda: {83634: {"original_url": "publisher"}})

    def fail(*args):
        raise URLError("archive unavailable")

    monkeypatch.setattr(source, "download_feed", fail)
    with pytest.raises(URLError, match="archive unavailable"):
        source.fetch()


def test_processing_errors_remain_fatal(outage, monkeypatch):
    def fail(names):
        raise ValueError("bad schema")

    monkeypatch.setattr(monthly, "cmd_process", fail)
    with pytest.raises(ValueError, match="bad schema"):
        monthly.refresh(*outage)
