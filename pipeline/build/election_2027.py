"""Compact lazy-loaded Election 2027 campaign data contract."""

from __future__ import annotations

import json
from ..core.store import load_interim, write_web

REQUIRES = ["fr_presidential_2027"]
PRODUCES = ["election_2027.json"]

# Curated bridge from PresiTracker's 17 campaign themes to independently measured FranceCiv lenses.
# This mapping is editorial infrastructure, not a claim that a proposal causes or predicts local values.
THEME_LENSES = {
    "eco": ["commune_income", "commune_poverty", "unemployment", "house_price", "energy_poor_housing"],
    "ent": ["private_job_density", "private_establishment_density", "industry", "unemployment", "employment_rate"],
    "fis": ["commune_income", "commune_poverty", "homeownership", "house_price"],
    "fin": ["essential_services", "employment_rate", "commune_income"],
    "ret": ["seniors", "commune_poverty", "commune_income", "employment_rate"],
    "edu": ["primary_schools", "secondary_schools", "higher_education", "libraries"],
    "san": ["gp_access", "dentist_access", "nurse_access", "midwife_access", "hospital_services"],
    "def": [],
    "eur": ["employment_rate", "gdp_capita", "higher_education"],
    "etr": ["gdp_capita", "employment_rate"],
    "imm": ["immigration", "commune_immigration", "growth", "density"],
    "sec": ["violence", "burglary", "drug_trafficking", "law_enforcement"],
    "ecol": ["energy_poor_housing", "efficient_housing", "renewable_capacity", "fine_particles", "road_noise_exposure", "park_area"],
    "inst": ["abstention_2022", "abstention_history", "first_round_turnout_2022"],
    "num": ["fiber", "mobile_5g", "mobile_operators", "higher_education"],
    "log": ["house_price", "apartment_price", "social_housing", "vacancy", "second_homes", "housing_land_consumption", "commute_out_share"],
    "agr": ["farm_density", "farmland", "vineyards", "land_consumption", "water_deficit"],
}
# Labels used when a mapped id is absent from the current lens catalog; validation reports rather than inventing data.
THEME_LENS_LABELS = {
    "median_income": "Median income", "poverty": "Poverty", "unemployment": "Unemployment", "house_price": "House prices",
    "energy_poverty": "Energy-poor housing", "private_jobs": "Private employment", "private_establishments": "Private establishments",
    "industry": "Industrial employment", "job_accessibility": "Job accessibility", "homeownership": "Homeownership",
    "public_services": "Public services", "employment_rate": "Employment rate", "elderly_share": "Older residents",
    "schools": "Schools", "middle_schools": "Middle schools", "high_schools": "High schools", "higher_education": "Higher education",
    "universities": "Universities", "gp_access": "GP access", "dentist_access": "Dentist access", "nurse_access": "Nurse access",
    "midwife_access": "Midwife access", "hospitals": "Hospitals", "military_personnel": "Military personnel",
    "defense_bases": "Defense bases", "gdp_capita": "GDP per capita", "ports": "Ports", "airports": "Airports",
    "immigration": "Immigration", "population_growth": "Population growth", "density": "Population density",
    "violent_crime": "Violent crime", "burglaries": "Burglaries", "drug_offences": "Drug offences",
    "police_gendarmerie": "Police and gendarmerie", "efficient_housing": "Energy-efficient housing",
    "renewable_capacity": "Renewable electricity", "air_quality_pm25": "PM2.5 air pollution", "noise_exposure": "Noise exposure",
    "protected_land": "Protected land", "abstention_2022": "Abstention 2022", "abstention_history": "Abstention history",
    "broadband_coverage": "Broadband coverage", "mobile_coverage": "Mobile coverage", "apartment_price": "Apartment prices",
    "social_housing": "Social housing", "vacancy": "Vacant homes", "second_homes": "Second homes",
    "housing_land_consumption": "Housing-driven land take", "commuting_out": "Commuting out", "farm_density": "Farm density",
    "farmland": "Farmland", "cropland_resource": "Cropland", "pasture_resource": "Pasture", "vineyard_resource": "Vineyards",
    "land_consumption": "Land consumed since 2011", "water_deficit": "Climatic water deficit",
}


def normalize_sponsorship_rows(rows):
    """Normalize Constitutional-Council sponsorship rows without retaining officeholder names.

    The 2022 file validates the parser/schema; the same aggregation is intended for the 2027 feed once it exists.
    Parrainages are elected officials' procedural support, not vote intention.
    """
    candidates = {}
    departments = {}
    dates = {}
    for row in rows or []:
        cand = str(row.get("Candidat") or "").strip()
        dep = str(row.get("Departement") or "").strip()
        date = str(row.get("DatePublication") or "")[:10]
        if not cand or not dep:
            continue
        candidates[cand] = candidates.get(cand, 0) + 1
        departments.setdefault(cand, set()).add(dep)
        dates[cand] = max(dates.get(cand, ""), date)
    return [
        {"candidate": c, "sponsorships": n, "departments": len(departments.get(c, [])), "latestPublication": dates.get(c)}
        for c, n in sorted(candidates.items(), key=lambda x: x[0])
    ]

def compact_measure(m):
    return {k: m.get(k) for k in ("id", "themeKey", "subthemeKey", "title", "detail", "kind", "status", "firstSeen", "lastChanged", "sourceIds") if m.get(k) is not None}


def compact_candidate(c):
    out = {k: c.get(k) for k in ("id", "firstName", "lastName", "sortName", "party", "partyShort", "status", "statusDate", "statusSourceIds", "bio", "currentRoles", "birthYear", "websiteUrl") if c.get(k) is not None}
    out["measures"] = [compact_measure(m) for m in c.get("measures") or [] if m.get("status") == "active"]
    return out


def compact_source(s):
    return {k: s.get(k) for k in ("title", "publisher", "url", "date", "kind") if s.get(k) is not None}


def compact_poll(p):
    return {k: p.get(k) for k in ("id", "institute", "sponsors", "fieldworkStart", "fieldworkEnd", "publishedAt", "population", "sampleSize", "method", "margin", "noticeUrl", "reportUrl", "round", "hypotheses") if p.get(k) is not None}


def norm_name(s):
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFKD", str(s or "").lower()) if ch.isalnum())


def build():
    src = load_interim("fr_presidential_2027")
    pt = src["presitracker"]
    candidates = [compact_candidate(c) for c in pt.get("candidates", []) if c.get("status") != "retire"]
    # Sort by a neutral deterministic key rather than polling or measure-count prominence.
    candidates.sort(key=lambda c: (c.get("sortName") or c.get("lastName") or c.get("id") or "").lower())
    sources = {sid: compact_source(s) for sid, s in (pt.get("sources") or {}).items()}
    warnings = []
    swipe_rows = src["swipe"]["programs"]
    pt_names = {norm_name(f"{c.get('firstName','')} {c.get('lastName','')}") for c in candidates}
    swipe_names = {norm_name(r.get("candidat")) for r in swipe_rows}
    missing = sorted(swipe_names - pt_names)
    if missing:
        warnings.append(f"{len(missing)} Swipe candidate names did not exactly match PresiTracker names")

    theme_context = []
    for theme in pt.get("themes", []):
        ids = THEME_LENSES.get(theme.get("key"), [])
        theme_context.append({
            "themeKey": theme.get("key"),
            "lenses": [{"id": lid, "name": THEME_LENS_LABELS.get(lid, lid.replace("_", " "))} for lid in ids],
        })

    doc = {
        "version": 1,
        "updatedAt": pt.get("updatedAt"),
        "schemaVersion": pt.get("schemaVersion"),
        "election": pt.get("election"),
        "themes": pt.get("themes", []),
        "sources": sources,
        "candidates": candidates,
        "questionnaire": pt.get("questionnaire"),
        "polls": [compact_poll(p) for p in pt.get("polls", [])],
        "agenda": pt.get("agenda", []),
        "campaignEvents": pt.get("campaignEvents", []),
        "swipe": {
            "programs": src["swipe"]["programs"],
            "measureRows": len(src["swipe"]["measures"]),
        },
        "themeContext": theme_context,
        "sponsorships": {
            "status": "active" if src.get("sponsorship_2027") else "awaiting_official_2027_feed",
            "current": normalize_sponsorship_rows(src.get("sponsorship_2027")),
            "reference2022": normalize_sponsorship_rows(src.get("sponsorship_reference_2022")),
            "meaning": "Validated signatures of eligible elected officials; never voter support or polling.",
        },
        "capabilities": {
            "candidateStatus": "unofficial until the Constitutional Council publishes the list in March 2027",
            "sponsorships": "future-ready; no official 2027 validated-sponsorship feed is available yet",
            "results": "future-ready; no 2027 election results exist yet",
        },
        "editorialRules": [
            "Campaign measures are national political positions, not local impact estimates.",
            "Map layers are independent territorial context, not vote intention or candidate support.",
            "Candidates are presented in deterministic alphabetical order with equal visual weight.",
            "Measure counts describe documentation coverage and must not be interpreted as program quality or size.",
        ],
        "validation": {"warnings": warnings, "activeCandidates": len(candidates)},
    }
    write_web("election_2027.json", doc)


def check(web_dir):
    doc = json.loads((web_dir / "election_2027.json").read_text())
    ids = [c["id"] for c in doc["candidates"]]
    assert len(ids) == len(set(ids)) and len(ids) >= 35
    theme_keys = {t["key"] for t in doc["themes"]}
    assert len(theme_keys) >= 17
    measures = [m for c in doc["candidates"] for m in c.get("measures", [])]
    assert len(measures) >= 1500
    assert all(m.get("id") and m.get("themeKey") in theme_keys and m.get("title") for m in measures)
    source_ids = set(doc["sources"])
    dangling = sum(1 for m in measures for sid in m.get("sourceIds", []) if sid not in source_ids)
    assert dangling == 0
    assert len(doc.get("polls", [])) >= 50 and len(doc.get("themeContext", [])) >= 17
    assert doc["capabilities"]["sponsorships"].startswith("future-ready")
    return [("PASS", f"election_2027.json: {len(ids)} tracked active/potential candidates, {len(measures)} sourced measures, {len(doc['polls'])} polls")]
