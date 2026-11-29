"""Road-safety lenses from police-recorded injury accidents."""

from collections import defaultdict

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.insets import transform_real_point
from ..core.store import load_interim, load_interim_payload, write_web
from .connectivity import nearest_land, shape_weights

REQUIRES = ["_world", "fr_boundaries", "fr_road_accidents"]
PRODUCES = ["road_safety.json"]
RAMP = ["#20242b", "#4d3f57", "#8e4761", "#cf5a50", "#f0a44a", "#ffe08a"]


def percentile(vals, p):
    xs = sorted(v for v in vals if v is not None)
    return xs[min(len(xs) - 1, max(0, round((p / 100) * (len(xs) - 1))))] if xs else None


def lens(lens_id, name, emoji, unit, vals, desc):
    return {"id": lens_id, "group": "transport", "name": name, "icon": lens_id, "emoji": emoji,
            "unit": unit, "format": "float" if "share" not in unit else "pct", "scale": "linear",
            "domain": [percentile(vals, 2), percentile(vals, 98)], "ramp": RAMP, "higher_is": "worse",
            "source": "fr_road_accidents", "description": desc, "values": vals}


def build():
    world = load_interim("_world")
    bounds = load_interim("fr_boundaries")
    accidents = load_interim("fr_road_accidents")
    grid = HexGrid(**world["grid"])
    proj = MapProjection(**world["projection"])
    weights = shape_weights(world, grid, proj, bounds["communes"])
    pop = defaultdict(float)
    for c in bounds["communes"]:
        for cell, weight in weights.get(c["code"], {}).items():
            pop[cell] += (c.get("population") or 0) * weight

    acc, casualties, killed, serious, night, urban, intersection = (defaultdict(float) for _ in range(7))
    unmatched = 0
    for row in accidents["rows"]:
        x, y = proj(*transform_real_point(row["lon"], row["lat"]))
        cell = nearest_land(world, grid, x, y)
        if cell < 0 or world["owner"][cell] < 0:
            unmatched += 1
            continue
        acc[cell] += 1
        casualties[cell] += row["casualties"]
        killed[cell] += row["killed"]
        serious[cell] += row["serious"]
        night[cell] += bool(row.get("night"))
        urban[cell] += bool(row.get("urban"))
        intersection[cell] += bool(row.get("intersection"))

    acc_rate, serious_rate, killed_rate, severity, night_share, urban_share, intersection_share = [], [], [], [], [], [], []
    for i in range(grid.size):
        if world["owner"][i] < 0 or pop[i] < 100:
            acc_rate.append(None); serious_rate.append(None); killed_rate.append(None); severity.append(None); night_share.append(None); urban_share.append(None); intersection_share.append(None)
        else:
            acc_rate.append(round(acc[i] * 100000 / pop[i], 1))
            serious_rate.append(round(serious[i] * 100000 / pop[i], 1))
            killed_rate.append(round(killed[i] * 100000 / pop[i], 1))
            severity.append(round(serious[i] / casualties[i], 4) if casualties[i] else 0)
            night_share.append(round(night[i] / acc[i], 4) if acc[i] else None)
            urban_share.append(round(urban[i] / acc[i], 4) if acc[i] else None)
            intersection_share.append(round(intersection[i] / acc[i], 4) if acc[i] else None)
    method = ("Police-recorded 2025 BAAC accidents are mapped by their reported coordinates. Resident denominators distribute commune census populations over commune polygons. "
              "Rates are exposure-normalized by residents only, not traffic volume; sparse areas can be unstable and police recording practices differ by territory.")
    write_web("road_safety.json", {
        "version": 1, "vintage": load_interim_payload("fr_road_accidents")["vintage"], "sources": ["fr_road_accidents"],
        "group": {"id": "transport", "name": "Transport"}, "accident_rows": len(accidents["rows"]), "unmatched_rows": unmatched,
        "lenses": [
            lens("injury_accidents", "Injury road accidents", "🚨", "accidents / 100k residents", acc_rate, "Police-recorded injury road accidents per 100,000 residents in 2025. " + method),
            lens("serious_road_casualties", "Serious road casualties", "🏥", "people / 100k residents", serious_rate, "People killed or hospitalised in police-recorded road accidents per 100,000 residents in 2025. " + method),
            lens("road_deaths", "Road deaths", "⚠️", "people / 100k residents", killed_rate, "People killed in police-recorded road accidents per 100,000 residents in 2025. " + method),
            lens("road_casualty_severity", "Road casualty severity", "🩹", "share of casualties", severity, "Killed or hospitalised casualties as a share of all injury-accident casualties in each hex. This severity ratio is unstable where casualty counts are small. " + method),
            lens("night_accident_share", "Night injury accidents", "🌙", "share of accidents", night_share, "Police-recorded injury accidents occurring at night or twilight as a share of local injury accidents in 2025. Shares are unstable where accident counts are small. " + method),
            lens("urban_accident_share", "Urban injury accidents", "🏙️", "share of accidents", urban_share, "Police-recorded injury accidents occurring inside an urban area as a share of local injury accidents in 2025, using the BAAC urban/rural location field. Shares are unstable where accident counts are small. " + method),
            lens("intersection_accident_share", "Intersection injury accidents", "✝️", "share of accidents", intersection_share, "Police-recorded injury accidents occurring at or near an intersection as a share of local injury accidents in 2025. Shares are unstable where accident counts are small. " + method),
        ],
    })


def check(web_dir):
    import json
    doc = json.loads((web_dir / "road_safety.json").read_text())
    assert len(doc["lenses"]) == 7 and doc["accident_rows"] > 40_000
    vals = [v for l in doc["lenses"][:3] for v in l["values"] if v]
    assert len(vals) > 1000
    return [("PASS", f"road_safety.json: {doc['accident_rows']} accidents, {len(doc['lenses'])} lenses")]
