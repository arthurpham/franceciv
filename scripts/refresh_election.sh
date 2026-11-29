#!/usr/bin/env bash
# Incremental Election 2027 refresh. Unlike the monthly full-data refresh, this path only
# needs administrative boundaries, election results and campaign tracking inputs; the stable
# hex geometry is reconstructed from the committed world contract.
set -euo pipefail
export PYTHONPATH=.

# Historical election files and boundaries are stable enough to reuse from the Actions cache.
# PresiTracker/Swipe inputs are high-frequency and must be forced, otherwise a restored cache
# would silently make the refresh a no-op.
uv run python -m pipeline fetch fr_boundaries fr_elections
uv run python -m pipeline process fr_boundaries

if [ ! -f data/interim/_world.json ]; then
  uv run python scripts/bootstrap_world_interim.py
fi

uv run python -m pipeline fetch fr_presidential_2027 --force
uv run python -m pipeline process fr_elections fr_presidential_2027

CATALOG_SOURCE_IDS=fr_boundaries,fr_elections,fr_presidential_2027 \
  uv run python -m pipeline build election_2027 election_geography catalog trust --force

# Lens names can gain new election years/candidates. Translation is useful but must not block
# factual data publication when the machine-translation endpoint is unavailable.
if ! uv run python scripts/update_i18n.py; then
  echo "warning: French draft translation refresh failed; keeping existing i18n_fr.json" >&2
fi

uv run pytest -q
uv run python -m pipeline check
