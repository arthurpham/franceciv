"""Ministry school directory."""

import csv
from collections import Counter, defaultdict

from ..core.source import Source, SourceInfo

URL = "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-annuaire-education/exports/csv?select=code_departement,type_etablissement,etat&use_labels=false"
FILE = "schools_by_department.csv"


class FrenchSchools(Source):
    info = SourceInfo(
        id="fr_schools",
        title="Annuaire de l'Éducation nationale",
        publisher="Ministry of National Education",
        homepage="https://www.data.gouv.fr/datasets/annuaire-de-leducation",
        license="Licence Ouverte 2.0",
        description="Directory of open public and private schools, by establishment type and department.",
        used_for=["School-access lenses"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        counts = defaultdict(Counter)
        total = 0
        with open(self.raw_dir / FILE, encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                if r["etat"] != "OUVERT":
                    continue
                dep = r["code_departement"]
                if len(dep) == 3 and dep.startswith("0"):
                    dep = dep.lstrip("0").zfill(2)
                typ = r["type_etablissement"] or "Other"
                counts[dep][typ] += 1
                total += 1
        # An interrupted CSV export can still have valid rows and a 200 status.
        primary = sum(c["Ecole"] for c in counts.values())
        secondary = sum(c["Collège"] + c["Lycée"] for c in counts.values())
        covered = sum(1 for c in counts.values() if c["Ecole"] and (c["Collège"] or c["Lycée"]))
        if primary < 40_000 or secondary < 12_000 or covered < 100:
            raise ValueError(f"Incomplete school directory: {primary} primary, {secondary} secondary, {covered} departments")
        rows = [{"department": dep, **dict(c)} for dep, c in sorted(counts.items())]
        return {"vintage": "Annuaire de l'Éducation nationale, current export", "_files": [FILE], "departments": rows, "total": total}
