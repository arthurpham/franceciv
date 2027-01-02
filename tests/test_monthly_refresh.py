from urllib.error import HTTPError, URLError

import pytest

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


@pytest.mark.parametrize("sid,error", [("fr_electricity", ValueError("schema")), ("etopo", URLError("network"))])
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
