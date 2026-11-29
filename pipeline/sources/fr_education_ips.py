"""Ministry of Education social-position index (IPS) for lower-secondary schools."""

import csv
import gzip
import io

from ..core.source import Source, SourceInfo

URL = "https://data.education.gouv.fr/api/explore/v2.1/catalog/datasets/fr-en-ips_colleges/exports/csv?lang=fr&timezone=Europe%2FParis&use_labels=false&delimiter=%3B"


class FrenchEducationIps(Source):
    info = SourceInfo(
        id="fr_education_ips",
        title="Lower-secondary school social-position index",
        publisher="Ministry of National Education / data.education.gouv.fr",
        homepage="https://data.education.gouv.fr/explore/dataset/fr-en-ips_colleges/",
        license="Licence Ouverte 2.0",
        description="Annual social-position index (IPS) of public and private lower-secondary schools. Higher IPS means a more socially advantaged intake; it is not a measure of school quality.",
        used_for=["Education social-position lenses"],
    )

    def fetch(self, force=False):
        self.download(URL, "ips_colleges.csv.gz", force=force, expect_binary=True)

    def process(self):
        raw = (self.raw_dir / "ips_colleges.csv.gz").read_bytes()
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";"))
        years = sorted({r.get("rentree_scolaire", "") for r in rows})
        latest = years[-1]
        out = []
        for r in rows:
            if r.get("rentree_scolaire") != latest:
                continue
            try:
                ips = float(r.get("ips") or "")
            except ValueError:
                continue
            out.append({
                "commune": (r.get("code_insee_de_la_commune") or "").strip(),
                "ips": ips,
                "sector": "private" if "priv" in (r.get("secteur") or "").lower() else "public",
            })
        return {
            "vintage": f"School social-position index, {latest}",
            "_files": ["ips_colleges.csv.gz"],
            "year": latest,
            "rows": out,
        }
