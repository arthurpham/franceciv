"""Commune-level historical first-round presidential-election geography."""

from collections import Counter, defaultdict

from ..core.geo import MapProjection
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from .connectivity import shape_weights

REQUIRES = ["_world", "fr_boundaries", "fr_elections"]
PRODUCES = ["election_geography.json"]
RAMP = ["#202442", "#384f88", "#3979a8", "#43a58e", "#a8bd57", "#f2cf5b"]
CAT_RAMP = ["#4256a1", "#c94f4f", "#4f9f7a", "#b98542", "#8e6bb8", "#5a9fc9", "#c76f9f", "#88984e", "#d1835d", "#668baf", "#a65f68", "#6aa49d"]
CANDIDATE_LABELS = {
    "ARTHAUD": "Nathalie Arthaud", "ROUSSEL": "Fabien Roussel", "MACRON": "Emmanuel Macron", "LASSALLE": "Jean Lassalle",
    "LE PEN": "Marine Le Pen", "ZEMMOUR": "Éric Zemmour", "MÉLENCHON": "Jean-Luc Mélenchon", "HIDALGO": "Anne Hidalgo",
    "JADOT": "Yannick Jadot", "PÉCRESSE": "Valérie Pécresse", "POUTOU": "Philippe Poutou", "DUPONT-AIGNAN": "Nicolas Dupont-Aignan",
    "FILLON": "François Fillon", "HAMON": "Benoît Hamon", "ASSELINEAU": "François Asselineau", "CHEMINADE": "Jacques Cheminade",
}


def slug_name(name):
    import re
    import unicodedata
    ascii_name = "".join(ch for ch in unicodedata.normalize("NFKD", str(name).lower()) if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "_", ascii_name).strip("_") or "candidate"


def pct(vals, q):
    xs = sorted(v for v in vals if v is not None)
    return xs[min(len(xs) - 1, max(0, round((q / 100) * (len(xs) - 1))))] if xs else 0


def numeric_lens(lens_id, name, emoji, unit, fmt, vals, desc, source="fr_elections"):
    return {"id": lens_id, "group": "politics", "name": name, "icon": lens_id, "emoji": emoji, "unit": unit, "format": fmt,
            "scale": "linear", "domain": [pct(vals, 2), pct(vals, 98)], "ramp": RAMP, "higher_is": "neutral", "source": source,
            "description": desc, "values": vals}


def aggregate(world, rows, weights):
    """Distribute commune vote counts over commune polygons; denominator is added once per commune contribution."""
    acc = defaultdict(lambda: {"registered": 0.0, "abstentions": 0.0, "voters": 0.0, "valid": 0.0, "candidates": Counter()})
    for code, row in rows.items():
        cells = weights.get(code)
        if not cells:
            continue
        for cell, weight in cells.items():
            a = acc[cell]
            for key in ("registered", "abstentions", "voters", "valid"):
                a[key] += (row.get(key) or 0) * weight
            for name, votes in (row.get("candidates") or {}).items():
                a["candidates"][name] += votes * weight
    return acc


def build():
    world = load_interim("_world")
    bounds = load_interim("fr_boundaries")
    elections = load_interim("fr_elections")
    grid = HexGrid(**world["grid"])
    proj = MapProjection(**world["projection"])
    weights = shape_weights(world, grid, proj, bounds["communes"])
    history = elections.get("first_round_history", {})
    agg = {year: aggregate(world, rows, weights) for year, rows in history.items()}
    method = ("Definitive commune vote counts are distributed spatially over commune polygons and reweighted within each hex. "
              "Shares use valid first-round ballots; turnout uses registered voters. Vote results describe ballots cast, not current opinion.")

    def ratio(year, fn, digits=4):
        vals = []
        for i in range(grid.size):
            a = agg[year].get(i)
            value = fn(a) if a and a["valid"] and world["owner"][i] >= 0 else None
            vals.append(round(value, digits) if value is not None else None)
        return vals

    lenses = []
    turnout = {}
    years = sorted(history)
    for year in years:
        turnout[year] = ratio(year, lambda a: a["voters"] / a["registered"] if a["registered"] else None)
        lenses.append(numeric_lens(f"first_round_turnout_{year}", f"First-round turnout {year}", "🗳️", "share of registered voters", "pct", turnout[year],
                                   f"Voters as a share of registered voters in the {year} presidential first round. {method}"))
    latest_year, previous_year = years[-1], years[-2]
    change = [round(turnout[latest_year][i] - turnout[previous_year][i], 4) if turnout[latest_year][i] is not None and turnout[previous_year][i] is not None else None for i in range(grid.size)]
    lenses.append(numeric_lens("first_round_turnout_change", f"Turnout change {previous_year}–{latest_year}", "📉", "percentage points", "pp", change,
                               f"Change in first-round turnout between the {previous_year} and {latest_year} presidential elections. Positive values mean higher turnout in {latest_year}. " + method))

    for year in years:
        frag = ratio(year, lambda a: (lambda z: 1 / z if z else None)(sum((v / a["valid"]) ** 2 for v in a["candidates"].values())), 3)
        margin = ratio(year, lambda a: (lambda vs: (vs[0] - vs[1]) / a["valid"] if len(vs) > 1 else None)(sorted(a["candidates"].values(), reverse=True)))
        lenses.extend([
            numeric_lens(f"first_round_fragmentation_{year}", f"Vote fragmentation {year}", "🧩", "effective candidates", "float", frag,
                         f"Effective number of candidates in the {year} first round, calculated as one divided by the sum of squared vote shares. Higher values mean a more fragmented local vote. {method}"),
            numeric_lens(f"first_round_margin_{year}", f"First-round margin {year}", "🏁", "share of valid votes", "pct", margin,
                         f"Winner's vote count minus runner-up's vote count, divided by valid ballots, in the {year} first round. {method}"),
        ])
        names = sorted({n for a in agg[year].values() for n in a["candidates"]}, key=lambda n: CANDIDATE_LABELS.get(n, n.title()))
        cats = [{"name": CANDIDATE_LABELS.get(n, n.title())} for n in names]
        index = {n: k for k, n in enumerate(names)}
        leader = []
        for i in range(grid.size):
            a = agg[year].get(i)
            leader.append(index[max(a["candidates"], key=a["candidates"].get)] if a and a["valid"] and a["candidates"] and world["owner"][i] >= 0 else None)
        lenses.append({"id": f"first_round_leader_{year}", "group": "politics", "name": f"First-round leader {year}", "icon": f"first_round_leader_{year}",
                       "emoji": "🏆", "unit": "leading candidate", "format": "category", "scale": "categorical", "domain": [0, len(cats) - 1],
                       "ramp": CAT_RAMP[:len(cats)], "categories": cats, "higher_is": "neutral", "source": "fr_elections",
                       "description": f"Candidate with the most valid first-round votes in each hex in {year}. This is a historical result, not current support. {method}", "values": leader})

    year = latest_year
    national = Counter()
    for row in history[year].values():
        national.update(row.get("candidates", {}))
    for name, _ in national.most_common():
        label = CANDIDATE_LABELS.get(name, name.title())
        vals = ratio(year, lambda a, n=name: a["candidates"].get(n, 0) / a["valid"])
        lenses.append(numeric_lens(f"first_round_{year}_{slug_name(name)}", f"{label} first round {year}", "🗳️", "share of valid votes", "pct", vals,
                                   f"{label}'s share of valid first-round votes in the {year} presidential election. {method}"))
    write_web("election_geography.json", {
        "version": 1,
        "vintage": f"{', '.join(years)} presidential first rounds, definitive commune results",
        "sources": ["fr_elections"],
        "group": {"id": "politics", "name": "Politics"},
        "lenses": lenses,
    })


def check(web_dir):
    import json
    doc = json.loads((web_dir / "election_geography.json").read_text())
    leader_ids = [l["id"] for l in doc["lenses"] if l["id"].startswith("first_round_leader_")]
    assert leader_ids
    latest = sorted(x.rsplit("_", 1)[-1] for x in leader_ids)[-1]
    leaders = [l for l in doc["lenses"] if l["id"] == f"first_round_leader_{latest}"][0]
    shares = [l for l in doc["lenses"] if l["id"].startswith(f"first_round_{latest}_") and l["id"] != f"first_round_leader_{latest}"]
    assert len(shares) == len(leaders["categories"])
    assert sum(v is not None for v in leaders["values"]) > 3000
    return [("PASS", f"election_geography.json: {len(doc['lenses'])} historical first-round lenses")]
