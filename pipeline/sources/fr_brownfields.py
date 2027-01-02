"""Cartofriches brownfield-site inventory."""

import csv
import re

from ..core.fetch import read_manifest
from ..core.source import Source, SourceInfo

URL = "https://www.data.gouv.fr/api/1/datasets/r/74feb3ed-5f9f-4ef8-8fab-b0128d569a99"
POINT = re.compile(r"POINT\s*\(([-0-9.]+)\s+([-0-9.]+)\)")


class FrenchBrownfields(Source):
    info = SourceInfo(
        id="fr_brownfields",
        title="Sites referenced in Cartofriches",
        publisher="Cerema / Datafoncier",
        homepage="https://www.data.gouv.fr/datasets/sites-references-dans-cartofriches",
        license="Licence Ouverte / Open Licence",
        description="Standardized national Cartofriches export of identified brownfield sites. Rows are heterogeneous local inventories with different survey dates and completeness; absence of a site is not proof that no brownfield exists. Point coordinates are inventory locations, not legal parcel boundaries. Surface values above 5 km² or non-numeric values are treated as unreliable inventory metadata and excluded from surface lenses while retaining the site itself.",
        used_for=["Brownfield-site density and land-area lenses"],
    )

    def fetch(self, force=False):
        self.download(URL, "friches-standard.csv", force=force)

    def process(self):
        rows = []
        skipped = 0
        statuses = {}
        with open(self.raw_dir / "friches-standard.csv", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f, delimiter=";"):
                match = POINT.match(row.get("geompoint") or "")
                if not match:
                    skipped += 1
                    continue
                try:
                    surface = float(row.get("unite_fonciere_surface") or 0)
                except ValueError:
                    surface = None
                status = (row.get("site_statut") or "").strip().lower() or "unknown"
                statuses[status] = statuses.get(status, 0) + 1
                rows.append({
                    "id": row.get("site_id"), "name": row.get("site_nom") or "Unnamed site",
                    "commune": row.get("comm_insee"), "type": row.get("site_type") or None,
                    "status": status, "surface_m2": surface if surface is not None and surface <= 5_000_000 else None,
                    "lon": float(match.group(1)), "lat": float(match.group(2)),
                    "updated": row.get("site_actu_date") or row.get("site_identif_date") or None,
                })
        if len(rows) < 25_000 or skipped > len(rows) * 0.05:
            raise ValueError(f"unexpected Cartofriches coverage: {len(rows)} geocoded rows, {skipped} skipped")
        dates = sorted(r["updated"] for r in rows if r["updated"] and re.match(r"20\d\d", r["updated"]))
        retrieved = read_manifest(self.id).get("friches-standard.csv", {}).get("retrieved")
        vintage = "Cartofriches standardized export"
        if retrieved:
            vintage += f", retrieved {retrieved[:10]}"
        return {
            "vintage": vintage,
            "_files": ["friches-standard.csv"],
            "rows": rows,
            "statuses": statuses,
            "ungeocoded_rows": skipped,
            "oversized_or_unknown_surface_rows": sum(r["surface_m2"] is None for r in rows),
        }
