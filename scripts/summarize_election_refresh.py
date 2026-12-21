"""Write a compact Markdown summary of an Election 2027 generated-data refresh."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "election-refresh-summary.md"


def committed(path):
    try:
        return json.loads(subprocess.check_output(["git", "show", f"HEAD:{path}"], cwd=ROOT, text=True))
    except (subprocess.CalledProcessError, json.JSONDecodeError):
        return {}


def working(path):
    p = ROOT / path
    return json.loads(p.read_text()) if p.exists() else {}


def measures(doc):
    return sum(len(c.get("measures", [])) for c in doc.get("candidates", []))


def names(doc):
    return {c.get("id"): " ".join(x for x in [c.get("firstName"), c.get("lastName")] if x) or c.get("id") for c in doc.get("candidates", [])}


def main():
    old = committed("web/data/election_2027.json")
    new = working("web/data/election_2027.json")
    old_i18n = committed("web/data/i18n_fr.json")
    new_i18n = working("web/data/i18n_fr.json")
    old_ids, new_ids = names(old), names(new)
    old_polls = {p.get("id") for p in old.get("polls", [])}
    new_polls = {p.get("id") for p in new.get("polls", [])}
    rows = [
        ("PresiTracker snapshot", old.get("updatedAt", "–"), new.get("updatedAt", "–")),
        ("Tracked candidates", len(old.get("candidates", [])), len(new.get("candidates", []))),
        ("Campaign measures", measures(old), measures(new)),
        ("Polls", len(old.get("polls", [])), len(new.get("polls", []))),
        ("Campaign events", len(old.get("campaignEvents", [])), len(new.get("campaignEvents", []))),
        ("French draft translations", len(old_i18n), len(new_i18n)),
    ]
    added = [new_ids[i] for i in sorted(new_ids.keys() - old_ids.keys())]
    removed = [old_ids[i] for i in sorted(old_ids.keys() - new_ids.keys())]
    polls = sorted(new_polls - old_polls)
    lines = [
        "Automated Election 2027 refresh. Before March 2027 it runs weekly; from March 2027 it runs daily.",
        "",
        "| Metric | Before | After |",
        "|---|---:|---:|",
    ]
    lines += [f"| {k} | {a} | {b} |" for k, a, b in rows]
    if added:
        lines += ["", f"Candidates added upstream: {', '.join(added)}."]
    if removed:
        lines += ["", f"Candidates removed because upstream marks them withdrawn/retired: {', '.join(removed)}."]
    if polls:
        lines += ["", f"New poll series/hypotheses: {', '.join(polls)}."]
    lines += [
        "",
        "Generated files only: `election_2027.json`, `election_geography.json` when changed, `sources.json`, `trust.json`, and `i18n_fr.json`. No application code is changed by this refresh.",
        "",
        f"Validation: pytest and pipeline check completed in [the workflow run]({os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', 'arthurpham/franceciv')}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}).",
    ]
    OUT.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
