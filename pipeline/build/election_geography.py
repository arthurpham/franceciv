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


def with_candidate_rows(rows):
    """Add the two-candidate mapping expected by aggregate() to second-round rows."""
    out = {}
    for code, row in rows.items():
        if row.get("candidates"):
            out[code] = row
            continue
        out[code] = {**row, "candidates": {"MACRON": row.get("macron") or 0, "LE PEN": row.get("le_pen") or 0}}
    return out


def build():
    world = load_interim("_world")
    bounds = load_interim("fr_boundaries")
    elections = load_interim("fr_elections")
    grid = HexGrid(**world["grid"])
    proj = MapProjection(**world["projection"])
    weights = shape_weights(world, grid, proj, bounds["communes"])
    history = elections.get("first_round_history", {})
    second_history = elections.get("history", {})
    agg = {year: aggregate(world, rows, weights) for year, rows in history.items()}
    second_agg = {year: aggregate(world, with_candidate_rows(rows), weights) for year, rows in second_history.items()}
    method = ("Definitive commune vote counts are distributed spatially over commune polygons and reweighted within each hex. "
              "Shares use valid first-round ballots; turnout uses registered voters. Vote results describe ballots cast, not current opinion.")

    def ratio_for(agg_map, year, fn, digits=4):
        vals = []
        for i in range(grid.size):
            a = agg_map[year].get(i)
            value = fn(a) if a and a["valid"] and world["owner"][i] >= 0 else None
            vals.append(round(value, digits) if value is not None else None)
        return vals

    def ratio(year, fn, digits=4):
        return ratio_for(agg, year, fn, digits)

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
    second_years = sorted(second_agg)
    second_method = ("Definitive commune vote counts are distributed spatially over commune polygons and reweighted within each hex. "
                     "Shares use valid second-round ballots; turnout uses registered voters. Vote results describe ballots cast, not current opinion.")
    second_turnout = {}
    second_macron = {}
    for year in second_years:
        second_turnout[year] = ratio_for(second_agg, year, lambda a: a["voters"] / a["registered"] if a["registered"] else None)
        second_macron[year] = ratio_for(second_agg, year, lambda a: a["candidates"].get("MACRON", 0) / a["valid"])
        le_pen = ratio_for(second_agg, year, lambda a: a["candidates"].get("LE PEN", 0) / a["valid"])
        margin = ratio_for(second_agg, year, lambda a: abs(a["candidates"].get("MACRON", 0) - a["candidates"].get("LE PEN", 0)) / a["valid"])
        lenses.extend([
            numeric_lens(f"second_round_turnout_{year}", f"Second-round turnout {year}", "🗳️", "share of registered voters", "pct", second_turnout[year],
                         f"Voters as a share of registered voters in the {year} presidential second round. {second_method}"),
            numeric_lens(f"second_round_macron_{year}", f"Macron second round {year}", "🗳️", "share of valid votes", "pct", second_macron[year],
                         f"Emmanuel Macron's share of valid second-round votes in the {year} presidential election. {second_method}"),
            numeric_lens(f"second_round_le_pen_{year}", f"Le Pen second round {year}", "🗳️", "share of valid votes", "pct", le_pen,
                         f"Marine Le Pen's share of valid second-round votes in the {year} presidential election. {second_method}"),
            numeric_lens(f"second_round_margin_{year}", f"Second-round margin {year}", "🏁", "share of valid votes", "pct", margin,
                         f"Absolute vote-share margin between the two second-round candidates in {year}. {second_method}"),
        ])
        names = ["MACRON", "LE PEN"]
        cats = [{"name": CANDIDATE_LABELS[n]} for n in names]
        index = {n: k for k, n in enumerate(names)}
        winner = []
        for i in range(grid.size):
            a = second_agg[year].get(i)
            winner.append(index[max(a["candidates"], key=a["candidates"].get)] if a and a["valid"] and world["owner"][i] >= 0 else None)
        lenses.append({"id": f"second_round_winner_{year}", "group": "politics", "name": f"Second-round winner {year}", "icon": f"second_round_winner_{year}",
                       "emoji": "🏆", "unit": "winning candidate", "format": "category", "scale": "categorical", "domain": [0, 1],
                       "ramp": CAT_RAMP[:2], "categories": cats, "higher_is": "neutral", "source": "fr_elections",
                       "description": f"Candidate with the most valid second-round votes in each hex in {year}. This is a historical result, not current support. {second_method}", "values": winner})
    if len(second_years) >= 2:
        latest2, previous2 = second_years[-1], second_years[-2]
        turnout_change2 = [round(second_turnout[latest2][i] - second_turnout[previous2][i], 4) if second_turnout[latest2][i] is not None and second_turnout[previous2][i] is not None else None for i in range(grid.size)]
        macron_change = [round(second_macron[latest2][i] - second_macron[previous2][i], 4) if second_macron[latest2][i] is not None and second_macron[previous2][i] is not None else None for i in range(grid.size)]
        lenses.extend([
            numeric_lens("second_round_turnout_change", f"Second-round turnout change {previous2}–{latest2}", "📉", "percentage points", "pp", turnout_change2,
                         f"Change in second-round turnout between the {previous2} and {latest2} presidential elections. Positive values mean higher turnout in {latest2}. {second_method}"),
            numeric_lens("second_round_macron_change", f"Macron share change {previous2}–{latest2}", "📈", "percentage points", "pp", macron_change,
                         f"Change in Emmanuel Macron's second-round vote share between {previous2} and {latest2}. Positive values mean a higher Macron share in {latest2}; this compares results, not individual voters. {second_method}"),
        ])

    write_web("election_geography.json", {
        "version": 1,
        "vintage": f"{', '.join(years)} presidential first and second rounds, definitive commune results",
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
