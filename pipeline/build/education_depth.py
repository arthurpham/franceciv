"""Education social-position lenses."""

from collections import defaultdict

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from .connectivity import shape_weights

REQUIRES = ["_world", "fr_boundaries", "fr_education_ips"]
PRODUCES = ["education_depth.json"]
RAMP = ["#40223d", "#6b3f70", "#8e6f91", "#7d9bb3", "#84c7ae", "#f2e394"]


def percentile(vals, p):
    xs = sorted(v for v in vals if v is not None)
    return xs[min(len(xs) - 1, max(0, round((p / 100) * (len(xs) - 1))))] if xs else None


def lens(lens_id, name, emoji, unit, vals, desc, higher="neutral"):
    return {"id": lens_id, "group": "people", "name": name, "icon": lens_id, "emoji": emoji,
            "unit": unit, "format": "float" if "share" not in unit else "pct", "scale": "linear",
            "domain": [percentile(vals, 2), percentile(vals, 98)], "ramp": RAMP, "higher_is": higher,
            "source": "fr_education_ips", "description": desc, "values": vals}


def build():
    world = load_interim("_world")
    bounds = load_interim("fr_boundaries")
    ips = load_interim("fr_education_ips")
    vintage = load_interim_payload("fr_education_ips")["vintage"]
    grid = HexGrid(**world["grid"])
    proj = MapProjection(**world["projection"])
    weights = shape_weights(world, grid, proj, bounds["communes"])
    threshold = percentile([r["ips"] for r in ips["rows"]], 20)
    acc = defaultdict(lambda: {"sum": 0.0, "n": 0.0, "low": 0.0, "pubsum": 0.0, "pubn": 0.0, "prisum": 0.0, "prin": 0.0})
    matched = 0
    communes = {c["code"] for c in bounds["communes"]}
    for row in ips["rows"]:
        cells = weights.get(row["commune"])
        if row["commune"] not in communes or not cells:
            continue
        matched += 1
        low = row["ips"] <= threshold
        for cell, weight in cells.items():
            a = acc[cell]
            a["sum"] += row["ips"] * weight; a["n"] += weight; a["low"] += low * weight
            prefix = "pri" if row["sector"] == "private" else "pub"
            a[prefix + "sum"] += row["ips"] * weight; a[prefix + "n"] += weight

    mean, low_share, gap = [], [], []
    for i in range(grid.size):
        a = acc.get(i)
        if world["owner"][i] < 0 or not a or not a["n"]:
            mean.append(None); low_share.append(None); gap.append(None)
        else:
            mean.append(round(a["sum"] / a["n"], 1))
            low_share.append(round(a["low"] / a["n"], 4))
            gap.append(round(a["prisum"] / a["prin"] - a["pubsum"] / a["pubn"], 1) if a["prin"] and a["pubn"] else None)
    method = ("School IPS values are unweighted school observations allocated over their commune polygons. This shows the social position of school intakes, not educational quality, outcomes, or the social composition of all residents. "
              "Low-share uses the national lowest IPS quintile among schools in the source year. Sparse areas may have no lower-secondary school in their commune.")
    write_web("education_depth.json", {
        "version": 1, "vintage": vintage, "sources": ["fr_education_ips"], "group": {"id": "people", "name": "People"},
        "school_rows": len(ips["rows"]), "matched_school_rows": matched, "low_ips_threshold": round(threshold, 1),
        "lenses": [
            lens("school_ips", "School social-position index", "🏫", "mean IPS", mean, "Mean social-position index (IPS) of lower-secondary schools. Higher values mean a more socially advantaged intake. " + method),
            lens("school_low_ips_share", "Low-IPS schools", "📚", "share of schools", low_share, "Share of lower-secondary school observations in the national lowest IPS quintile. " + method, higher="worse"),
            lens("school_private_public_ips_gap", "Private-public IPS gap", "⚖️", "IPS points", gap, "Mean private-school IPS minus mean public-school IPS where both sectors are present. Positive values mean private schools have more advantaged intakes on average. " + method),
        ],
    })


def check(web_dir):
    import json
    doc = json.loads((web_dir / "education_depth.json").read_text())
    assert len(doc["lenses"]) == 3 and doc["school_rows"] > 6000 and doc["matched_school_rows"] > 6000
    vals = [v for v in doc["lenses"][0]["values"] if v is not None]
    assert len(vals) > 1000 and 70 < sum(vals) / len(vals) < 130
    return [("PASS", f"education_depth.json: {doc['matched_school_rows']} matched schools")]
