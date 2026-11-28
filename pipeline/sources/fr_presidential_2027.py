"""Independent structured data about the 2027 French presidential campaign."""

from __future__ import annotations

import csv
import io
import json
import urllib.request

from ..core.source import Source, SourceInfo

PRESITRACKER_URL = "https://raw.githubusercontent.com/fcroiseaux/presitracker2027-data/main/presitracker-data.json"
SWIPE_PROGRAMS_URL = "https://static.data.gouv.fr/resources/programmes-presidentielle-2027-qui-a-publie-son-programme-quand-et-les-mesures-par-theme-swipe-your-president/20261125-112014/programmes-presidentielle-2027.csv"
SWIPE_MEASURES_URL = "https://static.data.gouv.fr/resources/programmes-presidentielle-2027-qui-a-publie-son-programme-quand-et-les-mesures-par-theme-swipe-your-president/20261125-112023/mesures-des-programmes-par-theme.csv"
PARRAINAGES_2022_URL = "https://static.data.gouv.fr/resources/parrainages-des-candidats-a-lelection-presidentielle-francaise-de-2022/20220307-183354/parrainagestotal.json"
SWIPE_DATASET = "programmes-presidentielle-2027-qui-a-publie-son-programme-quand-et-les-mesures-par-theme-swipe-your-president"


def dataset_resources(slug):
    """Resources for an exact data.gouv dataset slug, or an empty list when unavailable/not published yet."""
    try:
        with urllib.request.urlopen(f"https://www.data.gouv.fr/api/1/datasets/{slug}/", timeout=20) as r:
            data = json.load(r)
    except Exception:
        return []
    return [r for r in data.get("resources", []) if r.get("url")]


def latest_dataset_resource(slug, fmt="json"):
    rows = [r for r in dataset_resources(slug) if str(r.get("format", "")).lower() == fmt]
    rows.sort(key=lambda r: str(r.get("last_modified") or ""), reverse=True)
    return rows[0]["url"] if rows else None


def resource_containing(resources, text, fmt):
    rows = [r for r in resources if text.lower() in str(r.get("title", "")).lower() and str(r.get("format", "")).lower() == fmt]
    rows.sort(key=lambda r: str(r.get("last_modified") or ""), reverse=True)
    return rows[0]["url"] if rows else None


def read_csv_text(path):
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="replace")
    sample = text[:4096]
    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t") if sample.strip() else csv.excel
    return list(csv.DictReader(io.StringIO(text), dialect=dialect))


class Presidential2027(Source):
    info = SourceInfo(
        id="fr_presidential_2027",
        title="2027 presidential campaign tracker and programs",
        publisher="PresiTracker2027; Swipe Your President",
        homepage="https://www.data.gouv.fr/datasets/presidentielle-2027-candidatures-programmes-mesure-par-mesure-et-sondages-presitracker2027",
        license="Licence Ouverte / Open Licence 2.0",
        description="Independent, non-official structured tracking of declared and potential candidates, dated campaign measures, "
        "questionnaire positions, polls and election-agenda events, cross-checked against Swipe Your President's conservative "
        "program-publication dataset. Candidate status is not official until the Constitutional Council publishes the candidate list.",
        used_for=["Election 2027 advisor", "Programs × territory context mode", "2027 poll explorer"],
    )

    def fetch(self, force=False):
        self.download(PRESITRACKER_URL, "presitracker-data.json", force=force)
        swipe_resources = dataset_resources(SWIPE_DATASET) if not self.offline else []
        self.download(resource_containing(swipe_resources, "Suivi des programmes", "csv") or SWIPE_PROGRAMS_URL, "swipe-programmes.csv", force=force)
        self.download(resource_containing(swipe_resources, "Mesures des programmes", "csv") or SWIPE_MEASURES_URL, "swipe-mesures.csv", force=force)
        # Constitutional-Council open data from 2022 is the schema/reference implementation for the future 2027 tracker.
        self.download(PARRAINAGES_2022_URL, "parrainages-2022-reference.json", force=force)
        if not self.offline:
            url2027 = latest_dataset_resource("parrainages-des-candidats-a-lelection-presidentielle-francaise-de-2027")
            if url2027:
                self.download(url2027, "parrainages-2027.json", force=force)

    def process(self):
        import json

        pt = json.loads((self.raw_dir / "presitracker-data.json").read_text(encoding="utf-8"))
        programs = read_csv_text(self.raw_dir / "swipe-programmes.csv")
        sponsorship_reference = json.loads((self.raw_dir / "parrainages-2022-reference.json").read_text(encoding="utf-8"))
        sponsorship_2027_path = self.raw_dir / "parrainages-2027.json"
        sponsorship_2027 = json.loads(sponsorship_2027_path.read_text(encoding="utf-8")) if sponsorship_2027_path.exists() else None
        measures = read_csv_text(self.raw_dir / "swipe-mesures.csv")
        active = [c for c in pt.get("candidates", []) if c.get("status") != "retire"]
        measured = sum(len(c.get("measures") or []) for c in active)
        print(f"    {len(active)} active/potential tracked candidates, {measured} PresiTracker measures, {len(measures)} Swipe rows")
        return {
            "vintage": f"PresiTracker updated {pt.get('updatedAt', 'unknown')}; Swipe CSV snapshot 2026-11-25",
            "_files": ["presitracker-data.json", "swipe-programmes.csv", "swipe-mesures.csv", "parrainages-2022-reference.json"] + (["parrainages-2027.json"] if sponsorship_2027 is not None else []),
            "presitracker": pt,
            "swipe": {"programs": programs, "measures": measures},
            "sponsorship_reference_2022": sponsorship_reference,
            "sponsorship_2027": sponsorship_2027,
        }
