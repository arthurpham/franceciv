"""Refresh monthly data while preserving published layers during known provider outages."""

import http.client
import json
import os
import sys
import urllib.error

from pipeline.__main__ import BUILDERS, BY_ID, cmd_build, cmd_fetch, cmd_process
from pipeline.core.fetch import UnexpectedContentError
from pipeline.core.paths import INTERIM, WEB_DATA

# Only these providers have confirmed outages. All other errors remain fatal.
OUTAGE_SOURCES = {
    "fr_electricity", "fr_flood", "fr_hazards", "fr_risk_perimeters",
    "fr_risk_zones", "fr_water_services",
}
NETWORK_ERRORS = (urllib.error.URLError, TimeoutError, ConnectionError,
                  http.client.HTTPException, UnexpectedContentError)
PARTIAL = INTERIM / "_partial_refresh"


def plan(builders, unavailable):
    """Keep dependent products together, including those consuming other web files."""
    blocked = set(unavailable)
    rebuild, retained = [], []
    for name, mod in builders.items():
        if blocked.intersection(mod.REQUIRES):
            blocked.update(mod.PRODUCES)
            retained.extend(mod.PRODUCES)
        else:
            rebuild.append(name)
    return rebuild, retained


def layout():
    world = json.loads((WEB_DATA / "world.json").read_text())
    return {key: world[key] for key in ("grid", "projection", "insets")}


def refresh(sources, builders, *, incremental=False):
    unavailable = set()
    for sid in sources:
        try:
            cmd_fetch([sid], force=incremental)
        except NETWORK_ERRORS as exc:
            if sid not in OUTAGE_SOURCES:
                raise
            print(f"::warning::{sid} unavailable ({exc}). Keeping published data.")
            unavailable.add(sid)

    rebuild, retained = plan(builders, unavailable)
    if retained:
        before = layout()
        for name in retained:
            if not name.endswith(".json") or not (WEB_DATA / name).is_file():
                raise RuntimeError(f"Missing published fallback for {name}")
        note = ("Partial refresh. Unavailable sources: " + ", ".join(sorted(unavailable))
                + ". Retained published files: " + ", ".join(retained))
        print(note)
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
                print(note, file=out)
        if os.getenv("GITHUB_ENV"):
            with open(os.environ["GITHUB_ENV"], "a") as out:
                print(f"REFRESH_NOTE={note}", file=out)

    needed = {key for name in rebuild for key in builders[name].REQUIRES}
    ready = [sid for sid in sources if sid in needed]
    if not ready:
        raise RuntimeError("No monthly sources available")
    cmd_process(ready)
    # Merge only refreshed source records. A partial download must never
    # replace the retrieval dates and URLs of the published fallback.
    os.environ["CATALOG_SOURCE_IDS"] = ",".join(ready)
    cmd_build(rebuild, force=True)
    if retained and layout() != before:
        raise RuntimeError("Cannot reuse published layers after a map layout change")
    if retained:
        PARTIAL.touch()
    else:
        PARTIAL.unlink(missing_ok=True)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        refresh(list(BY_ID), BUILDERS)
    else:
        sources, builders = sys.argv[1:]
        refresh(sources.split(), {name: BUILDERS[name] for name in builders.split()}, incremental=True)
