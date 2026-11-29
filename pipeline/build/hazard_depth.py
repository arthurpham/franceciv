"""Commune-weighted natural-disaster recognition lenses."""

from collections import defaultdict

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from .connectivity import shape_weights
from .time_dimension import land_area_by_cell

REQUIRES = ["_world", "fr_boundaries", "fr_hazards"]
PRODUCES = ["hazard_depth.json"]
RAMP = ["#263238", "#435f5a", "#6f8f5f", "#b99a55", "#dd7446"]


def percentile(vals, p):
    xs = sorted(v for v in vals if v)
    return xs[min(len(xs) - 1, max(0, round((p / 100) * (len(xs) - 1))))] if xs else None


def lens(lens_id, name, emoji, vals, desc):
    return {"id": lens_id, "group": "risk", "name": name, "icon": lens_id, "emoji": emoji,
            "unit": "recognitions / 100 km²", "format": "float", "scale": "linear",
            "domain": [0, percentile(vals, 98)], "ramp": RAMP, "higher_is": "worse",
            "source": "fr_hazards", "description": desc, "values": vals}


def build():
    world = load_interim("_world")
    bounds = load_interim("fr_boundaries")
    hazards = load_interim("fr_hazards")
    vintage = load_interim_payload("fr_hazards")["vintage"]
    grid = HexGrid(**world["grid"])
    proj = MapProjection(**world["projection"])
    weights = shape_weights(world, grid, proj, bounds["communes"])
    area = land_area_by_cell(world, grid)
    acc = defaultdict(lambda: defaultdict(float))
    matched = 0
    for code, row in hazards["communes"].items():
        cells = weights.get(code)
        if not cells:
            continue
        matched += 1
        for cell, weight in cells.items():
            for key in ("events", "flood", "drought", "storm", "ground"):
                acc[cell][key] += (row.get(key) or 0) * weight

    series = {key: [] for key in ("events", "flood", "drought", "ground")}
    for i in range(grid.size):
        land = area[i]
        for key in series:
            series[key].append(round(acc[i][key] * 100 / land, 2) if world["owner"][i] >= 0 and land else None)
    method = ("GASPAR catastrophe-naturelle recognitions since 2000 are distributed over current commune polygons. Counts are administrative insurance recognitions, not independent physical events or direct damage measurements; repeated recognitions can reflect exposure, vulnerability, reporting practice and insurance coverage.")
    write_web("hazard_depth.json", {
        "version": 1, "vintage": vintage, "sources": ["fr_hazards"], "group": {"id": "risk", "name": "Risk"},
        "commune_rows": len(hazards["communes"]), "matched_communes": matched,
        "lenses": [
            lens("catnat_recognitions", "Natural-disaster recognitions", "🌪️", series["events"], "All catastrophe-naturelle recognitions per 100 km² since 2000. " + method),
            lens("catnat_flood", "Flood recognitions", "🌊", series["flood"], "Flood-related catastrophe-naturelle recognitions per 100 km² since 2000. " + method),
            lens("catnat_drought", "Drought recognitions", "🏜️", series["drought"], "Drought catastrophe-naturelle recognitions per 100 km² since 2000. " + method),
            lens("catnat_ground", "Ground-movement recognitions", "⛰️", series["ground"], "Ground-movement catastrophe-naturelle recognitions per 100 km² since 2000, including clay shrink-swell where recognised. " + method),
        ],
    })


def check(web_dir):
    import json
    doc = json.loads((web_dir / "hazard_depth.json").read_text())
    assert len(doc["lenses"]) == 4 and doc["matched_communes"] > 20000
    assert sum(v is not None for v in doc["lenses"][0]["values"]) > 3000
    return [("PASS", f"hazard_depth.json: {doc['matched_communes']} communes with recognitions")]
