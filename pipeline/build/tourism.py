"""Tourism lenses."""

from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web

REQUIRES = ["_world", "fr_tourism", "fr_boundaries"]
PRODUCES = ["tourism.json"]
RAMP = ["#26324a", "#355d7a", "#4b907e", "#b8ad59", "#e2c35b"]


def percentile(vals, p):
    xs = sorted(v for v in vals if v is not None)
    return xs[min(len(xs) - 1, max(0, round((p / 100) * (len(xs) - 1))))] if xs else None


def build():
    world = load_interim("_world")
    tourism = load_interim("fr_tourism")
    boundaries = load_interim("fr_boundaries")
    nights = {d["code"]: d["hotel_nights"] for d in tourism["departments"]}
    foreign = {d["code"]: (d.get("foreign_hotel_nights") or 0) / d["hotel_nights"] for d in tourism["departments"] if d.get("hotel_nights")}
    arrivals = {d["code"]: d.get("hotel_arrivals") or 0 for d in tourism["departments"]}
    occupancy = {d["code"]: d.get("hotel_occupancy") for d in tourism["departments"] if d.get("hotel_occupancy") is not None}
    population = {}
    for c in boundaries["communes"]:
        population[c["department"]] = population.get(c["department"], 0) + (c.get("population") or 0)
    per_resident = {dep: nights[dep] / population[dep] for dep in nights if dep in population and population[dep]}
    arrivals_per_resident = {dep: arrivals[dep] / population[dep] for dep in arrivals if dep in population and population[dep]}
    vals, arrival_vals, foreign_vals, occupancy_vals = [], [], [], []
    counties = world["counties"]
    for ci in world["county"]:
        dep = counties[ci] if ci >= 0 else None
        vals.append(round(per_resident.get(dep, 0), 3) if dep in per_resident else None)
        arrival_vals.append(round(arrivals_per_resident.get(dep, 0), 3) if dep in arrivals_per_resident else None)
        foreign_vals.append(round(foreign.get(dep, 0), 4) if dep in foreign else None)
        occupancy_vals.append(round(occupancy.get(dep, 0), 4) if dep in occupancy else None)
    write_web("tourism.json", {
        "version": 1, "vintage": "INSEE tourist accommodation occupancy, 2024", "sources": ["fr_tourism"],
        "group": {"id": "tourism", "name": "Tourism"},
        "lenses": [{
            "id": "hotel_tourism", "group": "tourism", "name": "Hotel tourism", "icon": "tourism", "emoji": "🏨",
            "unit": "hotel nights per resident", "format": "float", "scale": "linear",
            "domain": [percentile(vals, 2), percentile(vals, 98)], "ramp": RAMP, "higher_is": "neutral",
            "source": "fr_tourism",
            "description": "Hotel nights spent in 2024 per department resident, from INSEE monthly hotel-occupancy statistics. This measures hotel tourism intensity, not all accommodation.",
            "values": vals,
        }, {
            "id": "hotel_arrivals", "group": "tourism", "name": "Hotel arrivals", "icon": "hotel_arrivals", "emoji": "🧳",
            "unit": "hotel arrivals per resident", "format": "float", "scale": "linear",
            "domain": [percentile(arrival_vals, 2), percentile(arrival_vals, 98)], "ramp": RAMP, "higher_is": "neutral",
            "source": "fr_tourism",
            "description": "Hotel arrivals in 2024 per department resident, from INSEE monthly hotel-occupancy statistics. Arrivals count check-ins rather than nights spent.",
            "values": arrival_vals,
        }, {
            "id": "foreign_hotel_share", "group": "tourism", "name": "Foreign hotel-night share", "icon": "foreign_hotel_share", "emoji": "🌍",
            "unit": "share of hotel nights", "format": "pct", "scale": "linear",
            "domain": [percentile(foreign_vals, 2), percentile(foreign_vals, 98)], "ramp": RAMP, "higher_is": "neutral",
            "source": "fr_tourism",
            "description": "Nights spent in hotels by foreign-resident tourists as a share of all hotel nights in 2024, aggregated by INSEE at department level. This does not include other accommodation types.",
            "values": foreign_vals,
        }, {
            "id": "hotel_occupancy", "group": "tourism", "name": "Hotel occupancy", "icon": "hotel_occupancy", "emoji": "🛏️",
            "unit": "average place occupancy", "format": "pct", "scale": "linear",
            "domain": [percentile(occupancy_vals, 2), percentile(occupancy_vals, 98)], "ramp": RAMP, "higher_is": "neutral",
            "source": "fr_tourism",
            "description": "Simple average of monthly hotel place-occupancy rates reported by INSEE for 2024, by department. Occupancy is a rate for available hotel places, not rooms.",
            "values": occupancy_vals,
        }],
    })


def check(web_dir):
    import json
    doc = json.loads((web_dir / "tourism.json").read_text())
    vals = [v for v in doc["lenses"][0]["values"] if v is not None]
    assert len(doc["lenses"]) == 4
    assert len(vals) > 2500 and 0 < sum(vals) / len(vals) < 20
    return [("PASS", f"tourism.json: hotel-tourism lens over {len(vals)} cells")]
