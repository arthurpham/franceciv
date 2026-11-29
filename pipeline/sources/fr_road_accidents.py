"""ONISR annual injury-road-accident database (BAAC)."""

import csv
from collections import Counter, defaultdict

from ..core.source import Source, SourceInfo

BASE = "https://static.data.gouv.fr/resources/bases-de-donnees-annuelles-des-accidents-corporels-de-la-circulation-routiere-annees-de-2005-a-2025/20261030"
FILES = {
    "caract": (f"{BASE}-141517/caract-2025.csv", "caract-2025.csv"),
    "usagers": (f"{BASE}-141441/usagers-2025.csv", "usagers-2025.csv"),
}


def num(text):
    try:
        return float(str(text).replace(",", "."))
    except (TypeError, ValueError):
        return None


class FrenchRoadAccidents(Source):
    info = SourceInfo(
        id="fr_road_accidents",
        title="Annual injury road-accident database (BAAC)",
        publisher="ONISR, Ministry of the Interior",
        homepage="https://www.data.gouv.fr/datasets/bases-de-donnees-annuelles-des-accidents-corporels-de-la-circulation-routiere-annees-de-2005-a-2025",
        license="Licence Ouverte 2.0",
        description="Police-recorded injury road accidents in 2025, joining accident coordinates to casualty severity by accident identifier.",
        used_for=["Road-safety accident and casualty lenses"],
    )

    def fetch(self, force=False):
        for url, fn in FILES.values():
            self.download(url, fn, force=force)

    def process(self):
        accidents = {}
        with open(self.raw_dir / FILES["caract"][1], encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                lat, lon = num(r.get("lat")), num(r.get("long"))
                if lat is None or lon is None:
                    continue
                accidents[r["Num_Acc"]] = {"lon": lon, "lat": lat, "night": r.get("lum") in {"3", "4", "5"}, "urban": r.get("agg") == "1", "intersection": r.get("int") not in {"", "1"}}
        counts = defaultdict(Counter)
        with open(self.raw_dir / FILES["usagers"][1], encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                acc = r.get("Num_Acc")
                grav = (r.get("grav") or "").strip()
                if acc in accidents and grav in {"1", "2", "3", "4"}:
                    counts[acc][grav] += 1
        rows = []
        for acc, row in accidents.items():
            c = counts.get(acc, Counter())
            casualties = c["2"] + c["3"] + c["4"]
            rows.append({
                **row,
                "casualties": casualties,
                "killed": c["2"],
                "serious": c["2"] + c["3"],
            })
        return {
            "vintage": "ONISR BAAC injury road accidents, 2025",
            "_files": [x[1] for x in FILES.values()],
            "rows": rows,
        }
