#!/usr/bin/env python3
"""Reconstruct the lightweight `_world` interim needed by commune-level elective builders.

The committed `web/data/world.json` is the published spatial contract. Carrying its projection
there lets small refresh workflows rebuild electoral geography without re-downloading elevation,
land-cover and other heavy physical-geography inputs. Seven-point department samples are
recomputed from current administrative boundaries and reconciled with the committed final
`county` array, preserving the statistical metadata used by validation and density calculations.
"""

import json
import sys
from collections import Counter

from pipeline.build.world import COUNTY_SAMPLE_OFFSETS
from pipeline.core.geo import MapProjection, Shape, ShapeIndex
from pipeline.core.hexgrid import HexGrid
from pipeline.core.paths import WEB_DATA
from pipeline.core.store import load_interim, save_interim

REQUIRED = ("grid", "projection", "owner", "county", "states", "counties", "water", "cover", "pct")


def county_samples(world, bounds):
    grid = HexGrid(**world["grid"])
    proj = MapProjection(**world["projection"])
    counties = sorted(bounds["counties"], key=lambda c: c["geoid"])
    if [c["geoid"] for c in counties] != [c["geoid"] for c in world["counties"]]:
        sys.exit("current boundary departments do not match committed world.json counties")
    shapes = [Shape([[proj(lon, lat) for lon, lat in ring] for ring in c.get("rings", [])]) for c in counties]
    index = ShapeIndex(shapes, cell_km=60)
    county_state = [c["state_fips"] for c in counties]
    state_fips = [s["fips"] for s in world["states"]]
    out = []
    for i, owner in enumerate(world["owner"]):
        if owner < 0:
            out.append([])
            continue
        cx, cy = grid.center(*grid.col_row(i))
        samples = [index.locate(cx + dx, cy + dy) for dx, dy in COUNTY_SAMPLE_OFFSETS]
        final = world["county"][i]
        valid = [k for k in samples if k >= 0]
        expected = None
        if valid and 0 <= owner < len(state_fips):
            same = [k for k in valid if county_state[k] == state_fips[owner]]
            pool = same or valid
            expected = samples[0] if samples[0] in pool else Counter(pool).most_common(1)[0][0]
        # Borrowed, compact-department and sparse-archipelago centre samples were adjusted when
        # the world was built. The committed final county identifies exactly where that happened.
        if final >= 0 and expected != final:
            samples[0] = final
        elif final >= 0 and world["counties"][final]["geoid"] in {"986", "987"} and samples[0] < 0 and final in samples:
            samples[0] = final  # sparse-archipelago commune hexes are represented cartographically
        out.append(samples)
    return out


def main():
    world = json.loads((WEB_DATA / "world.json").read_text())
    missing = [key for key in REQUIRED if key not in world]
    if missing:
        sys.exit(f"web/data/world.json lacks {', '.join(missing)}; run the full world pipeline")
    grid_size = world["grid"]["cols"] * world["grid"]["rows"]
    for key in ("owner", "county", "water", "cover"):
        if len(world[key]) != grid_size:
            sys.exit(f"web/data/world.json {key} length does not match the grid")
    bounds = load_interim("fr_boundaries")
    save_interim("_world", {
        "grid": world["grid"],
        "projection": world["projection"],
        "owner": world["owner"],
        "county": world["county"],
        "county_samples": county_samples(world, bounds),
        "states": [s["fips"] for s in world["states"]],
        "counties": [c["geoid"] for c in world["counties"]],
        "water": world["water"],
        "cover": world["cover"],
        "pct": world["pct"],
        "bootstrap": "reconstructed from committed web/data/world.json and current administrative boundaries",
    })
    print("reconstructed data/interim/_world.json from committed world.json")


if __name__ == "__main__":
    main()
