"""sources.json – the Almanac's bibliography, generated from the registry + manifests.

Each source cites only the raw files its latest process() used (interim "files"),
or every manifest entry if it did not say.
"""

import os

from ..core.fetch import read_manifest
from ..core.store import load_interim_payload, write_web
from ..sources import SOURCES

REQUIRES: list[str] = []
PRODUCES = ["sources.json", "lens_index.json"]
RUN_LAST = True


def source_row(source):
    try:
        payload = load_interim_payload(source.id)
    except FileNotFoundError:
        payload = {}
    manifest = read_manifest(source.id)
    used = payload.get("files")  # raw files the latest process() said it used, else cite them all
    names = sorted(manifest) if used is None else [f for f in sorted(used) if f in manifest]
    if used is not None and len(names) < len(used):
        print(f"    ! {source.id}: {len(used) - len(names)} used file(s) missing from manifest")
    files = [
        {"file": name, "url": m["url"], "retrieved": m["retrieved"], "sha256": m["sha256"], "bytes": m["bytes"]}
        for name in names
        for m in [manifest[name]]
    ]
    return {**source.info.to_dict(), "vintage": payload.get("vintage"), "files": files}


def lens_index():
    import json

    from ..core.paths import WEB_DATA

    groups = []
    lenses = []
    seen_groups = set()
    for path in sorted(WEB_DATA.glob("*.json")):
        if path.name in {"lens_index.json", "sources.json", "trust.json"}:
            continue
        try:
            doc = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(doc, dict) or not isinstance(doc.get("lenses"), list) or not doc["lenses"]:
            continue
        group = doc.get("group")
        if group and group.get("id") not in seen_groups:
            groups.append(group)
            seen_groups.add(group.get("id"))
        for lens in doc["lenses"]:
            if not isinstance(lens, dict) or not lens.get("id"):
                continue
            item = {k: v for k, v in lens.items() if k not in {"values", "encoding"}}
            if isinstance(item.get("time"), dict):
                item["time"] = {k: v for k, v in item["time"].items() if k not in {"series", "encoding"}}
            item["data_file"] = path.name.removesuffix(".json")
            lenses.append(item)
    return {"version": 1, "groups": groups, "lenses": lenses}


def build() -> None:
    selected = {x for x in os.environ.get("CATALOG_SOURCE_IDS", "").split(",") if x}
    if selected:
        import json

        from ..core.paths import WEB_DATA

        rows = {s.id: source_row(s) for s in SOURCES if s.id in selected}
        missing = selected - rows.keys()
        if missing:
            raise KeyError(f"unknown CATALOG_SOURCE_IDS: {', '.join(sorted(missing))}")
        existing = json.loads((WEB_DATA / "sources.json").read_text())
        out = [rows.get(row.get("id"), row) for row in existing]
        print(f"    partial catalog update: {', '.join(sorted(rows))}")
    else:
        out = [source_row(s) for s in SOURCES]
    write_web("sources.json", out)
    write_web("lens_index.json", lens_index())
