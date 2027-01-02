"""Smoke tests for the France MVP data spine."""

import json
import os
from pathlib import Path

from pipeline.core.geo import Albers, MapProjection
from pipeline.core.hexgrid import HexGrid

ROOT = Path(__file__).resolve().parents[1]


def dense_lens_values(lens):
    vals = lens["values"]
    owner = web("world.json")["owner"]
    if lens.get("encoding") == "land-index-v1":
        dense = [None] * len(owner)
        k = 0
        for i, owner_index in enumerate(owner):
            if owner_index >= 0:
                dense[i] = vals[k] if k < len(vals) else None
                k += 1
        return dense
    if isinstance(vals, list):
        return vals
    dense = [None] * len(owner)
    for key, value in vals.items():
        dense[int(key)] = value
    return dense


def web(name):
    doc = json.load(open(ROOT / "web" / "data" / name, encoding="utf-8"))
    if isinstance(doc, dict) and isinstance(doc.get("lenses"), list):
        for lens in doc["lenses"]:
            if isinstance(lens, dict) and (isinstance(lens.get("values"), dict) or lens.get("encoding") == "land-index-v1"):
                lens["values"] = dense_lens_values(lens)
    return doc


def test_land_index_transport_contract():
    owner = web("world.json")["owner"]
    land_count = sum(v >= 0 for v in owner)
    packed = 0
    for path in (ROOT / "web" / "data").glob("*.json"):
        doc = json.load(open(path, encoding="utf-8"))
        if not isinstance(doc, dict) or not isinstance(doc.get("lenses"), list):
            continue
        for lens in doc["lenses"]:
            if lens.get("encoding") != "land-index-v1":
                continue
            packed += 1
            assert len(lens["values"]) == land_count
            dense = dense_lens_values(lens)
            assert len(dense) == len(owner) and all(v is None for i, v in enumerate(dense) if owner[i] < 0)
    assert packed > 100


def test_projection_round_trip():
    a = Albers()
    lon, lat = 2.3522, 48.8566
    assert a.inverse(*a(lon, lat)) == (lon, lat) or abs(a.inverse(*a(lon, lat))[0] - lon) < 1e-9


def test_committed_world_contract():
    w = web("world.json")
    n = w["grid"]["cols"] * w["grid"]["rows"]
    assert set(w["projection"]) == {"min_x", "max_y", "margin"}
    assert all(isinstance(w["projection"][k], (int, float)) for k in w["projection"])
    assert len(w["owner"]) == len(w["county"]) == len(w["water"]) == len(w["france_share"]) == n
    assert all(0 <= x <= 1 for x in w["france_share"])
    assert any(0 < x < 1 for x in w["france_share"])
    assert len(w["states"]) == 24
    assert {s["abbr"] for s in w["states"] if s.get("inset")} == {"GUA", "MTQ", "GUY", "REU", "MAY", "SPM", "STB", "SMT", "WAF", "PYF", "NCL"}
    assert len(w["insets"]) == 11
    assert len(w["counties"]) == 107
    assert 9000 < n < 20000


def test_lens_index_contract():
    index = web("lens_index.json")
    assert len(index["lenses"]) >= 300
    assert all("values" not in lens and "encoding" not in lens for lens in index["lenses"])
    assert all("series" not in lens.get("time", {}) for lens in index["lenses"])
    files = {lens["data_file"] for lens in index["lenses"]}
    assert {"road_safety", "education_depth", "lycee_outcomes", "lycee_pro_outcomes", "election_geography"} <= files
    assert len(web("lenses.json")["lenses"]) < len(index["lenses"])


def test_committed_france_core_contract():
    cities = web("cities.json")
    nation = web("nation.json")
    lenses = web("lenses.json")
    assert len(cities) >= 650
    paris = next(c for c in cities if c["id"] == "001")
    assert paris["name"] == "Paris"
    assert paris["population"] > 10_000_000
    assert paris["gdp"] > 500e9
    assert nation["nation"]["gdp"] > 2e12
    assert nation["nation"]["gdp_year"] == 2024
    assert "workplace employment" in next(y for y in nation["yields"] if y["key"] == "gold")["description"]
    assert all(c["homeownership"] is not None and c["second_homes"] is not None and c["vacancy"] is not None for c in cities if "976" not in c["counties"])
    assert any("976" in c["counties"] for c in cities)  # Mayotte is mapped; INSEE comparateur housing coverage is absent there.
    assert {x["key"] for x in nation["yields"]} == {"food", "production", "gold", "science", "culture"}
    assert {x["id"] for x in lenses["lenses"]} >= {"density", "gdp_capita", "forest", "farmland", "developed", "higher_education", "seniors", "immigration", "public_transit", "car_commuting"}
    assert len(lenses["lenses"][0]["values"]) == len(web("world.json")["owner"])
    counties = web("counties.json")
    ci = counties["columns"].index("cell")
    assert all(isinstance(r[ci], int) and 0 <= r[ci] < len(web("world.json")["owner"]) for r in counties["rows"])
    assert next(r for r in counties["rows"] if r[0] == "92")[ci] is not None
    by_id = {x["id"]: x for x in lenses["lenses"]}
    assert "out-of-school" in by_id["higher_education"]["unit"]
    # Known Paris (department 75) census ratios, rounded to the four decimals written by the builder.
    expected = {"higher_education": 0.6593, "seniors": 0.1768, "immigration": 0.2122, "public_transit": 0.6108, "car_commuting": 0.0898}
    world = web("world.json")
    paris_county = next(i for i, c in enumerate(world["counties"]) if c["geoid"] == "75")
    paris_cells = [i for i, c in enumerate(world["county"]) if c == paris_county and world["owner"][i] >= 0]
    assert paris_cells
    for lid, want in expected.items():
        assert all(abs(by_id[lid]["values"][i] - want) < 0.00005 for i in paris_cells), lid


def test_climate_and_hydrography_contracts():
    climate = web("climate.json")
    assert climate["covered_cells"] > 2500
    assert {l["id"] for l in climate["lenses"]} == {"temperature", "warming", "rainfall", "rainfall_change", "water_deficit", "water_deficit_change"}
    n = len(web("world.json")["owner"])
    for lens in climate["lenses"]:
        vals = [v for v in lens["values"] if v is not None]
        assert len(lens["values"]) == n
        assert len(vals) > 2500
    warming = next(l for l in climate["lenses"] if l["id"] == "warming")
    assert sum(v for v in warming["values"] if v is not None) / len([v for v in warming["values"] if v is not None]) > 0.5
    hydro = web("hydrography.json")
    assert len(hydro["rivers"]) > 1000
    assert any(r["name"] == "la Seine" for r in hydro["rivers"])


def test_connectivity_contracts():
    connectivity = web("connectivity.json")
    assert connectivity["covered_cells"] > 2500
    lens = connectivity["lenses"][0]
    assert lens["id"] == "fiber"
    vals = [v for v in lens["values"] if v is not None]
    assert len(vals) == connectivity["covered_cells"]
    assert all(0 <= v <= 1 for v in vals)
    ev = connectivity["lenses"][1]
    ev_vals = [v for v in ev["values"] if v is not None]
    assert ev["id"] == "ev_charging" and len(ev_vals) > 2500 and max(ev_vals) > 50
    assert connectivity["sources"] == ["fr_broadband", "fr_ev_charging", "fr_mobile_network"]
    mobile = next(l for l in connectivity["lenses"] if l["id"] == "mobile_operators")
    fiveg = next(l for l in connectivity["lenses"] if l["id"] == "mobile_5g")
    mv = [v for v in mobile["values"] if v is not None]
    fv = [v for v in fiveg["values"] if v is not None]
    assert len(connectivity["lenses"]) == 4 and len(mv) > 2500 and max(mv) <= 5
    assert len(fv) > 2500 and all(0 <= v <= 1 for v in fv)
    infra = web("infrastructure.json")
    assert len(infra["stations"]) >= 500
    assert len(infra["ports"]) >= 30
    assert max(s["passengers"] for s in infra["stations"]) > 100_000_000
    assert "methodology" in infra["rules"]["stations"]


def test_quality_of_life_contracts():
    quality = web("quality_life.json")
    assert {l["id"] for l in quality["lenses"]} == {"house_price", "apartment_price", "housing_liquidity", "apartment_sale_share", "gp_access", "nurse_access", "dentist_access", "midwife_access", "social_housing", "energy_poor_housing", "efficient_housing"}
    n = len(web("world.json")["owner"])
    assert all(len(l["values"]) == n for l in quality["lenses"])
    by_id = {l["id"]: l for l in quality["lenses"]}
    houses = [v for v in by_id["house_price"]["values"] if v is not None]
    gps = [v for v in by_id["gp_access"]["values"] if v is not None]
    assert len(houses) > 2500 and 500 < sum(houses) / len(houses) < 6000
    assert len(gps) > 2500 and 1 < sum(gps) / len(gps) < 5
    social = [v for v in by_id["social_housing"]["values"] if v is not None]
    assert len(social) > 2500 and 0.02 < sum(social) / len(social) < 0.20
    assert "Alsace-Moselle" in by_id["house_price"]["description"]


def w_county_index(world, geoid):
    return next(i for i, county in enumerate(world["counties"]) if county["geoid"] == geoid)


def test_time_dimension_contract():
    data = web("time.json")
    assert data["sources"] == ["fr_insee_stats", "fr_elections", "fr_housing_history", "fr_climate", "fr_migration", "fr_private_employment"]
    assert {l["id"] for l in data["lenses"]} == {
        "population_history", "housing_stock_history", "homeownership_history", "second_homes_history", "vacancy_history",
        "lepen_history", "macron_history", "abstention_history", "housing_price_history",
        "residential_mobility_history", "interdepartmental_migration_history",
        "temperature_history", "rainfall_history", "water_deficit_history",
        "births_history", "deaths_history", "natural_balance_history",
        "private_job_density_history", "private_establishment_density_history", "industrial_private_share_history",
    }
    n = len(web("world.json")["owner"])

    def dense(values):
        out = [None] * n
        if isinstance(values, dict):
            for i, v in values.items():
                out[int(i)] = v
        else:
            k = 0
            owner = web("world.json")["owner"]
            for i, owned in enumerate(owner):
                if owned >= 0:
                    out[i] = values[k] if k < len(values) else None
                    k += 1
        return out

    for lens in data["lenses"]:
        meta = lens["time"]
        assert meta["years"] == sorted(meta["years"]) and meta["default"] == meta["years"][-1]
        assert set(meta["series"]) == {str(y) for y in meta["years"]}
        assert meta["encoding"] == "land-index-v1"
        assert "values" not in lens
        meta["series"] = {year: dense(values) for year, values in meta["series"].items()}
        assert all(len(values) == n for values in meta["series"].values())
    scales = data["methodology"]["inset_display_area_over_real_area"]
    assert scales["972"] > 10 and scales["973"] < 0.6 and scales["987"] < 0.1 and scales["977"] > 20
    world = web("world.json")

    def inset_values(abbr, year=2023):
        idx = next(i for i, s in enumerate(world["states"]) if s["abbr"] == abbr)
        series = next(l for l in data["lenses"] if l["id"] == "population_history")["time"]["series"][str(year)]
        return [series[i] for i, owner in enumerate(world["owner"]) if owner == idx and series[i] is not None]

    # The inset affine transforms are large enough that forgetting ground-area conversion is demographically
    # implausible: island averages fall to roughly 25-40 people/km² instead of several hundred.
    for abbr in ("GUA", "MTQ", "REU"):
        vals = inset_values(abbr)
        assert vals and 150 < sum(vals) / len(vals) < 600
    guyane = inset_values("GUY")
    assert 100 < max(guyane) < 700
    pop = next(l for l in data["lenses"] if l["id"] == "population_history")
    assert pop["time"]["years"] == [1968, 1975, 1982, 1990, 1999, 2007, 2012, 2017, 2023]
    mean = lambda year: (lambda vals: sum(vals) / len(vals))([v for v in pop["time"]["series"][str(year)] if v is not None])
    assert mean(2023) > mean(1968)
    assert sum(v is not None for v in pop["time"]["series"]["1968"]) > 2500

    by_id = {l["id"]: l for l in data["lenses"]}
    assert by_id["lepen_history"]["time"]["years"] == [2017, 2022]
    paris_idx = w_county_index(world, "75")
    lepen = by_id["lepen_history"]["time"]["series"]
    paris_cells = [i for i, county in enumerate(world["county"]) if county == paris_idx]
    assert paris_cells and lepen["2022"][paris_cells[0]] > lepen["2017"][paris_cells[0]]

    price = by_id["housing_price_history"]
    method = data["methodology"].get("housing_price_method", "fixed-price-floor")
    assert method in {"fixed-price-floor", "adaptive-price-floor"}
    adaptive = method == "adaptive-price-floor"
    assert price["time"]["years"] == list(range(2014 if adaptive else 2021, 2026))
    assert price["source"] == "fr_housing_history"
    assert min(sum(v is not None for v in vals) for vals in price["time"]["series"].values()) > 2000
    assert min(v for vals in price["time"]["series"].values() for v in vals if v is not None) >= (300 if adaptive else 1000)

    mobility = by_id["residential_mobility_history"]["time"]["series"]
    assert all(0 <= v <= 0.3 for vals in mobility.values() for v in vals if v is not None)
    temperature = by_id["temperature_history"]["time"]["series"]
    mean_temp = lambda year: (lambda vals: sum(vals) / len(vals))([v for v in temperature[str(year)] if v is not None])
    assert mean_temp(2025) > mean_temp(1985)
    deficit_vals = [v for vals in by_id["water_deficit_history"]["time"]["series"].values() for v in vals if v is not None]
    assert min(deficit_vals) < 0 < max(deficit_vals)


def test_society_contract():
    data = web("society.json")
    assert data["sources"] == ["fr_insee_stats"] and len(data["lenses"]) == 8
    assert {l["id"] for l in data["lenses"]} == {"natural_balance", "net_migration", "business_density", "commune_income", "commune_poverty", "commune_homeownership", "commune_second_homes", "commune_vacancy"}
    for lens in data["lenses"]:
        vals = [v for v in lens["values"] if v is not None]
        assert len(vals) > 2500 and max(vals) > 0
    migration = [v for v in data["lenses"][1]["values"] if v is not None]
    assert min(migration) < 0 < max(migration)
    income = next(l for l in data["lenses"] if l["id"] == "commune_income")["values"]
    assert len(set(v for v in income if v is not None)) > 500


def test_new_caledonia_contract():
    data = web("new_caledonia.json")
    assert data["sources"] == ["fr_new_caledonia"] and len(data["lenses"]) == 9 and data["matched_communes"] == 33
    for lens in data["lenses"]:
        vals = [v for v in dense_lens_values(lens) if v is not None]
        assert lens["encoding"] == "sparse-index-v1" and 5 <= len(vals) <= 100 and min(vals) >= 0 and max(vals) <= 1
        assert len(set(vals)) > 5
    assert any(s["id"] == "fr_new_caledonia" for s in web("sources.json"))



def test_census_detail_contract():
    data = web("census_detail.json")
    assert data["sources"] == ["fr_insee_stats"] and len(data["lenses"]) == 12
    assert {l["id"] for l in data["lenses"]} == {
        "commune_unemployment", "commune_higher_education", "commune_seniors",
        "commune_public_transit", "commune_car_commuting", "commune_immigration",
        "commune_under20", "commune_over80", "commune_low_education",
        "commune_walk_commuting", "commune_bike_commuting", "commune_local_work",
    }
    for lens in data["lenses"]:
        vals = [v for v in lens["values"] if v is not None]
        assert len(vals) > 2500 and min(vals) >= 0 and max(vals) <= 1
        assert len(set(vals)) > 200
    transit = next(l for l in data["lenses"] if l["id"] == "commune_public_transit")["values"]
    assert max(v for v in transit if v is not None) > 0.5


def test_polynesia_contract():
    data = web("polynesia.json")
    assert data["sources"] == ["fr_polynesia"] and len(data["lenses"]) == 10 and data["matched_communes"] == 48
    for lens in data["lenses"]:
        vals = [v for v in dense_lens_values(lens) if v is not None]
        assert lens["encoding"] == "sparse-index-v1" and 5 <= len(vals) <= 150 and min(vals) >= 0 and max(vals) <= 1
        assert len(set(vals)) > 5
    assert any(s["id"] == "fr_polynesia" for s in web("sources.json"))


def test_wallis_futuna_contract():
    data = web("wallis_futuna.json")
    assert data["sources"] == ["fr_wallis_futuna"] and len(data["lenses"]) == 7 and data["matched_communes"] == 3
    for lens in data["lenses"]:
        vals = [v for v in dense_lens_values(lens) if v is not None]
        assert lens["encoding"] == "sparse-index-v1" and 2 <= len(vals) <= 60 and len(set(vals)) >= 2
    assert any(s["id"] == "fr_wallis_futuna" for s in web("sources.json"))


def test_mayotte_contract():
    data = web("mayotte.json")
    assert data["sources"] == ["fr_mayotte"] and len(data["lenses"]) == 12 and data["matched_communes"] == 17
    for lens in data["lenses"]:
        vals = [v for v in dense_lens_values(lens) if v is not None]
        assert lens["encoding"] == "sparse-index-v1" and 3 <= len(vals) <= 60
        assert min(vals) >= 0 and max(vals) <= 1 and len(set(vals)) > 3
    assert any(s["id"] == "fr_mayotte" for s in web("sources.json"))


def test_northern_com_contract():
    data = web("northern_com.json")
    assert data["sources"] == ["fr_northern_com"] and len(data["lenses"]) == 8 and data["matched_communes"] == 4
    for lens in data["lenses"]:
        vals = [v for v in dense_lens_values(lens) if v is not None]
        assert lens["encoding"] == "sparse-index-v1" and 2 <= len(vals) <= 60
        assert min(vals) >= 0 and max(vals) <= 1
    assert any(s["id"] == "fr_northern_com" for s in web("sources.json"))


def test_cycling_contract():
    data = web("cycling.json")
    assert data["sources"] == ["fr_cycling"] and len(data["lenses"]) == 2
    vals = [v for v in data["lenses"][0]["values"] if v is not None]
    prot = [v for v in data["lenses"][1]["values"] if v is not None]
    assert len(vals) > 2500 and max(vals) > 5 and len(prot) > 2000
    assert data["unmatched_network_km"] < 100


def test_economy_contract():
    data = web("economy.json")
    assert data["sources"] == ["fr_insee_stats"] and len(data["lenses"]) == 5
    for lens in data["lenses"]:
        vals = [v for v in lens["values"] if v is not None]
        assert len(vals) > 2500 and all(0 <= v <= 1 for v in vals)
    assert "knowledge_jobs" in {l["id"] for l in data["lenses"]}


def test_transit_contract():
    data = web("transit.json")
    assert data["sources"] == ["fr_transit_stops", "fr_transit_frequency"] and len(data["lenses"]) == 2
    vals = [v for v in data["lenses"][0]["values"] if v is not None]
    assert len(vals) > 2500 and data["out_of_map_stops"] < 20000
    assert any(v > 0 for v in vals) and "frequency" in data["lenses"][0]["description"]


def test_energy_system_contract():
    data = web("energy_system.json")
    assert data["sources"] == ["fr_energy", "fr_energy_network"] and len(data["lenses"]) == 14
    assert data["unmatched_capacity_mw"] < 1000
    assert {"transmission_network_density", "high_voltage_network_density", "non_overhead_transmission_share", "transmission_circuit_stacking", "transformation_site_density", "hv_transformation_site_density", "grid_connection_point_density"} <= {l["id"] for l in data["lenses"]}
    stacking = next(l for l in data["lenses"] if l["id"] == "transmission_circuit_stacking")
    stacking_vals = [v for v in stacking["values"] if v is not None]
    assert min(stacking_vals) >= 1 and 0.5 < sum(stacking_vals) / len(stacking_vals) < 2.5
    for lens in data["lenses"]:
        vals = [v for v in lens["values"] if v is not None]
        assert len(vals) > 2000 and len([v for v in vals if v]) > 10


def test_hex_grid_index_round_trip():
    g = HexGrid(8, 98, 107)
    i = g.index(42, 17)
    assert g.col_row(i) == (42, 17)


def test_resource_postprocessor_cache_invariants():
    """The resources builder patches states.json, then writes resources.json last.

    This ordering is what lets the mtime-based build cache treat resources.json as newer
    than its states.json input while still rebuilding after france_core refreshes states.
    """
    from pipeline.build import resources

    src = (ROOT / "pipeline" / "build" / "resources.py").read_text()
    assert "states.json" in resources.REQUIRES
    assert src.index('write_web("states.json"') < src.index('write_web("resources.json"')
    states = web("states.json")
    assert states and all(s.get("energy") is not None for s in states)
    assert sum((s["energy"] or {}).get("total", 0) > 0 for s in states) == 14
    resources = web("resources.json")
    national = resources["summary"]["national"]
    assert national["tidal"]["count"] == 1 and national["tidal"]["value"] == 240
    assert national["battery"]["count"] >= 8 and national["battery"]["value"] >= 900
    assert national["wind"]["count"] >= 140
    assert any(i["type"] == "tidal" and i["state"] == "BRE" for i in resources["items"])


def test_freight_trade_contract_uses_french_units():
    trade = web("trade.json")
    assert trade["sources"] == ["fr_freight"]
    assert trade["year"] == 2019
    assert len(trade["routes"]) == 40
    assert len(trade["zones"]) == 24
    assert all("value_musd" not in r for r in trade["routes"])
    assert all(r["volume_mtkm"] > 0 and len(r["path"]) >= 2 for r in trade["routes"])
    assert trade["routes"] == sorted(trade["routes"], key=lambda r: r["rank"])
    assert trade["national_mtkm"]["domestic"] >= sum(r["volume_mtkm"] for r in trade["routes"])
    assert {m["id"] for m in trade["modes"]} == {"truck", "rail", "water"}
    assert any(s["id"] == "fr_freight" for s in web("sources.json"))
    assert sum("001" in z["cities"] for z in trade["zones"]) == 1  # Paris belongs to the banner region only
    assert min(sum(r["modes"].values()) for r in trade["routes"]) > 0.999
    assert any(r.get("rail_suppressed") for r in trade["routes"])


def test_culture_wonders_contract():
    wonders = web("wonders.json")
    rows = wonders["wonders"]
    assert wonders["sources"] == ["fr_unesco", "fr_culture"]
    museums = [w for w in rows if w["rule"] == "museum_attendance"]
    universities = [w for w in rows if w["rule"] == "university_enrolment"]
    assert len(museums) == len(universities) == 12
    assert museums[0]["name"] == "musée du Louvre"
    assert museums[0]["metrics"]["visits"] > 8_000_000
    carnavalet = next(w for w in museums if "Carnavalet" in w["name"])
    assert carnavalet["metrics"]["visits"] == 1_624_576
    assert carnavalet["metrics"]["sites"] == 3
    assert universities[0]["name"] == "Université de Lille"
    assert universities[0]["metrics"]["students"] > 80_000
    assert {w["name"] for w in universities} >= {"Université de Lorraine", "Université Grenoble Alpes"}
    assert all(w["cell"] is not None and w["state"] for w in museums + universities)
    assert [w["metrics"]["visits"] for w in museums] == sorted((w["metrics"]["visits"] for w in museums), reverse=True)
    assert [w["metrics"]["students"] for w in universities] == sorted((w["metrics"]["students"] for w in universities), reverse=True)
    assert any(s["id"] == "fr_culture" for s in web("sources.json"))


def test_museum_attendance_parser_deduplicates_sites(tmp_path, monkeypatch):
    from pipeline.sources.fr_culture import FrenchCulture

    (tmp_path / "museofile.csv").write_text(
        "Identifiant|Nom_officiel|AUTNOM|Ville|Coordonnees|Domaine_thematique|URL\n"
        "M1|Test museum||Paris|48.8,2.3|History|example.fr\n",
        encoding="utf-8",
    )
    (tmp_path / "museum-attendance.csv").write_text(
        "IDPatrimostat;IDMuseofile;ferme;annee;total\n"
        "S1;M1;NON;2024;100\n"
        "S1;M1;NON;2024;120\n"
        "S2;M1;NON;2024;30\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(FrenchCulture, "raw_dir", property(lambda self: tmp_path))
    rows, year = FrenchCulture().museums()
    assert year == 2024
    assert rows[0]["visits"] == 150
    assert rows[0]["sites"] == 2


def test_commune_search_index_contract():
    data = web("communes.json")
    cols = {k: i for i, k in enumerate(data["columns"])}
    rows = data["communes"]
    assert len(rows) > 34_000
    assert cols["code"] == cols["name"] - 1
    paris = next(r for r in rows if r[cols["code"]] == "75056")
    assert paris[cols["name"]] == "Paris"
    assert paris[cols["population"]] > 2_000_000
    assert all(len(r) == len(data["columns"]) for r in rows[:100])
    assert paris[cols["median_income"]] > 20_000
    assert 0 < paris[cols["macron_share"]] < 1
    assert paris[cols["density"]] > 10_000
    assert rows == sorted(rows, key=lambda r: (-r[cols["population"]], r[cols["name"]], r[cols["code"]]))
    assert paris[cols["epci_name"]] == "Métropole du Grand Paris" and paris[cols["epci_population"]] > 7_000_000
    assert data["sources"] == ["fr_boundaries", "fr_insee_stats", "fr_elections", "fr_hazards"]
    assert data["hazard_years"][0] == 2000 and data["hazard_years"][1] >= 2024
    assert 0 < paris[cols["owner_share"]] < 1
    assert paris[cols["hazard_events"]] >= 0
    terval = next(r for r in rows if r[cols["code"]] == "85289")
    assert terval[cols["hazard_events"]] == 15  # 9 under Terval + 6 under pre-merger Breuil-Barret


def test_hazard_commune_resolver_stops_at_current_communes():
    from pipeline.sources.fr_hazards import commune_resolver

    current = [
        {"TYPECOM": "COM", "COM": "76095", "COMPARENT": ""},
        {"TYPECOM": "COM", "COM": "76108", "COMPARENT": ""},
        {"TYPECOM": "COM", "COM": "12218", "COMPARENT": ""},
        {"TYPECOM": "COMD", "COM": "12076", "COMPARENT": "12218"},
    ]
    movements = [
        {"DATE_EFF": "2012-01-01", "MOD": "32", "TYPECOM_AP": "COM", "COM_AV": "76095", "COM_AP": "76108"},
        {"DATE_EFF": "2014-01-01", "MOD": "21", "TYPECOM_AP": "COM", "COM_AV": "76108", "COM_AP": "76095"},
        {"DATE_EFF": "2014-01-01", "MOD": "21", "TYPECOM_AP": "COM", "COM_AV": "76108", "COM_AP": "76108"},
        {"DATE_EFF": "2016-01-01", "MOD": "32", "TYPECOM_AP": "COM", "COM_AV": "12114", "COM_AP": "12076"},
        {"DATE_EFF": "2016-01-01", "MOD": "32", "TYPECOM_AP": "COM", "COM_AV": "12218", "COM_AP": "12076"},
        {"DATE_EFF": "2024-03-04", "MOD": "50", "TYPECOM_AP": "COM", "COM_AV": "12076", "COM_AP": "12218"},
    ]
    resolve = commune_resolver(current, movements)
    assert resolve("76095") == "76095"  # Bihorel is current again; do not follow its obsolete merger
    assert resolve("12114") == "12218"  # Grand-Vabre reaches current Conques-en-Rouergue without cycling


def test_citizens_contract():
    data = web("citizens.json")
    paris = data["cities"]["001"]
    assert data["sources"] == ["fr_insee_stats"]
    assert len(data["cities"]) >= 170
    assert set(data["groups"]) == {"workforce", "age", "commute", "education", "nativity"}
    for row_id, n in data["figures"].items():
        row = paris[row_id]
        assert row is not None
        keys = [g["key"] for g in data["groups"][row_id]]
        assert set(row["counts"]) == set(keys)
        assert sum(row["counts"].values()) == row["total"]
        assert sum(row["figures"].values()) == n
        assert all(0 <= row["shares"][k] <= 1 for k in keys)
    assert paris["commute"]["shares"]["transit"] > data["national"]["commute"]["shares"]["transit"]
    assert paris["education"]["bachelors_plus"] > data["national"]["education"]["bachelors_plus"]
    assert 0 < paris["nativity"]["foreign_born"] < 1
    assert paris["workforce"] is not None
    assert sum(paris["workforce"]["figures"].values()) == 20
    assert paris["specialists"]


def test_military_contract():
    data = web("military.json")
    rows = data["installations"]
    assert data["sources"] == ["fr_military"]
    assert len(rows) == 50
    assert data["ranges"] == []
    assert not data["national"]["unmatched_bases"]
    assert data["national"]["published_total"] == 251_063
    assert data["national"]["personnel"]["total"] > 250_000
    toulon = next(r for r in rows if r["id"] == "base-toulon")
    assert toulon["personnel"] == 23_120 and toulon["tier"] == "major"
    assert toulon["seat_commune"] == "Toulon" and toulon["aav"] == "018"
    assert all(r["area_km2"] is None and r["cells"] is None for r in rows)
    assert all(r["component"] == "other" and r["joint"] for r in rows)
    paris = data["cities"]["001"]
    assert paris["aggregate_included"] and paris["tier"] == "fortress"
    assert data["cities"]["018"]["armed_forces"] == 23_120
    assert data["states"]["IDF"]["ile_de_france_aggregate"] == 20_131
    assert any(s["id"] == "fr_military" for s in web("sources.json"))


def test_agriculture_tourism_electricity_contracts():
    agriculture = web("agriculture.json")
    assert agriculture["sources"] == ["fr_corine", "fr_agreste"]
    assert {l["id"] for l in agriculture["lenses"]} == {"vineyards", "orchards", "farm_density", "average_farm_size"}
    vineyard_vals = [v for v in agriculture["lenses"][0]["values"] if v]
    assert len(vineyard_vals) > 100 and max(vineyard_vals) > 0.1
    density = next(l for l in agriculture["lenses"] if l["id"] == "farm_density")
    size = next(l for l in agriculture["lenses"] if l["id"] == "average_farm_size")
    density_vals = [v for v in density["values"] if v is not None]
    size_vals = [v for v in size["values"] if v is not None]
    assert len(density_vals) > 2500 and max(density_vals) > 100
    assert len(size_vals) > 2500 and 1 < sum(size_vals) / len(size_vals) < 100
    assert agriculture["agreste_blank_communes"] > 0

    tourism = web("tourism.json")
    assert tourism["sources"] == ["fr_tourism"]
    hotel = tourism["lenses"][0]
    vals = [v for v in hotel["values"] if v is not None]
    assert hotel["id"] == "hotel_tourism" and len(vals) > 2500
    assert 0.5 < sum(vals) / len(vals) < 10 and max(vals) > 10

    electricity = web("electricity.json")
    assert electricity["sources"] == ["fr_electricity"]
    assert {l["id"] for l in electricity["lenses"]} == {"electricity_use", "residential_electricity", "tertiary_electricity", "industrial_electricity", "agricultural_electricity", "small_business_electricity", "residential_electricity_share", "electric_heating_share", "heat_sensitive_electricity"}
    assert electricity["matched_communes"] > 30000 and electricity["unmatched_consumption_share"] < 0.02
    use = electricity["lenses"][0]
    vals = [v for v in use["values"] if v is not None]
    assert use["id"] == "electricity_use" and len(vals) > 2500
    assert 2 < sum(vals) / len(vals) < 10 and max(vals) < 70
    for extra in electricity["lenses"][1:]:
        sector_vals = [v for v in extra["values"] if v is not None]
        assert len(sector_vals) > 2500 and max(sector_vals) > 0
    assert any(s["id"] == "fr_tourism" for s in web("sources.json"))
    assert any(s["id"] == "fr_electricity" for s in web("sources.json"))
    assert any(s["id"] == "fr_energy_network" for s in web("sources.json"))


def test_heritage_contract():
    data = web("heritage.json")
    assert data["sources"] == ["fr_heritage"] and len(data["lenses"]) == 2
    vals = [v for v in data["lenses"][0]["values"] if v is not None]
    share = [v for v in data["lenses"][1]["values"] if v is not None]
    assert len(vals) > 2500 and max(vals) > 5 and len(share) > 1500
    assert all(0 <= v <= 1 for v in share)


def test_public_services_contract():
    data = web("public_services.json")
    assert data["sources"] == ["fr_crime", "fr_schools", "fr_public_equipment"]
    assert {l["id"] for l in data["lenses"]} == {"burglary", "violence", "primary_schools", "secondary_schools", "essential_services", "food_shops", "pharmacies", "culture_sports", "hospital_services", "childcare", "eldercare", "cinemas", "swimming_pools", "rail_station_access", "post_offices", "libraries", "france_services", "recycling_centers", "law_enforcement", "vehicle_theft", "payment_fraud", "drug_trafficking", "sexual_violence", "property_damage"}
    for lens in data["lenses"]:
        vals = [v for v in lens["values"] if v is not None]
        assert len(vals) > 2500 and max(vals) > 0, lens["id"]
    burglary = data["lenses"][0]["values"]
    assert 0.1 < sum(v for v in burglary if v is not None) / sum(v is not None for v in burglary) < 2
    assert any(s["id"] == "fr_crime" for s in web("sources.json"))
    assert any(s["id"] == "fr_schools" for s in web("sources.json"))
    essential = next(l for l in data["lenses"] if l["id"] == "essential_services")
    evs = [v for v in essential["values"] if v is not None]
    assert len(evs) > 2500 and max(evs) == 6


def test_risk_contract():
    data = web("risk.json")
    assert data["sources"] == ["fr_risk_zones", "fr_risk_perimeters"]
    assert {"clay_shrink_swell", "seismic_zone", "radon_potential", "forest_fire_perimeter", "avalanche_perimeter", "ground_movement_perimeter"} == {l["id"] for l in data["lenses"]}
    for lens in data["lenses"]:
        vals = [v for v in lens["values"] if v is not None]
        assert len(vals) > 2500 and all(0 <= v <= 1 for v in vals)
    clay = [v for v in data["lenses"][0]["values"] if v]
    assert len(clay) > 500


def test_nature_contract():
    data = web("nature.json")
    assert data["sources"] == ["fr_nature"]
    assert {l["id"] for l in data["lenses"]} == {"natura2000", "natura_habitat", "natura_birds", "znieff", "nature_reserve", "park_area"}
    vals = [v for v in data["lenses"][0]["values"] if v is not None]
    nonzero = [v for v in vals if v]
    assert len(vals) > 2500 and len(nonzero) > 1000
    assert 0.05 < sum(vals) / len(vals) < 0.3 and max(vals) == 1
    assert any(s["id"] == "fr_nature" for s in web("sources.json"))


def test_flood_contract():
    data = web("flood.json")
    assert data["sources"] == ["fr_flood"]
    assert [l["id"] for l in data["lenses"]] == ["flood_exposure", "coastal_submersion"]
    vals = [v for v in data["lenses"][0]["values"] if v is not None]
    nonzero = [v for v in vals if v]
    assert len(vals) > 2500 and len(nonzero) > 400
    assert max(vals) > 0.2 and 0.01 < sum(vals) / len(vals) < 0.4
    coastal = [v for v in data["lenses"][1]["values"] if v is not None]
    assert len([v for v in coastal if v]) > 70 and max(coastal) > 0.1
    assert any(s["id"] == "fr_flood" for s in web("sources.json"))


def test_statistical_geography_contract():
    epci = web("epci.json")
    iris = web("iris_index.json")
    neighborhoods = web("neighborhoods.json")
    assert len(epci["epcis"]) > 1200 and len(iris["iris"]) > 15_000
    assert sum(r[13] for r in iris["iris"]) > 15_000
    assert neighborhoods["sources"] == ["fr_iris"] and len(neighborhoods["lenses"]) == 4
    assert {l["id"] for l in neighborhoods["lenses"]} == {"neighborhood_density", "neighborhood_seniors", "neighborhood_immigration", "neighborhood_youth"}
    density = [v for v in neighborhoods["lenses"][0]["values"] if v is not None]
    seniors = [v for v in neighborhoods["lenses"][1]["values"] if v is not None]
    assert len(density) > 2500 and 20 < sum(density) / len(density) < 1000
    assert len(seniors) > 2500 and 0.05 < sum(seniors) / len(seniors) < 0.4
    assert any(s["id"] == "fr_iris" for s in web("sources.json"))


def test_mobility_contract():
    data = web("mobility.json")
    assert data["sources"] == ["fr_road_traffic"] and len(data["lenses"]) == 3
    vals = [v for v in data["lenses"][0]["values"] if v is not None]
    heavy = [v for v in data["lenses"][1]["values"] if v is not None]
    assert len(vals) > 500 and max(vals) > 100_000
    assert len(heavy) > 500 and all(0 <= v <= 1 for v in heavy)
    dist = next(l for l in data["lenses"] if l["id"] == "national_road_distance")["values"]
    measured_dist = [v for v in dist if v is not None]
    assert len(measured_dist) > 2500 and min(measured_dist) == 0 and max(measured_dist) < 300
    assert any(s["id"] == "fr_road_traffic" for s in web("sources.json"))


def test_transit_frequency_contract():
    data = web("transit.json")
    values = data["lenses"][1]["values"]
    vals = [v for v in values if v is not None]
    assert len(vals) > 2500 and len([v for v in vals if v > 0]) > 2000 and max(vals) > 100
    assert any(v == 0 for v in vals)
    assert data["suppressed_overlap_stops"] >= 0 and data["outside_france_frequency_stops"] >= 0
    world = web("world.json")
    for dep in ("59", "13", "31", "971"):
        assert any(values[i] and values[i] > 0 for i, ci in enumerate(world["county"]) if ci >= 0 and world["counties"][ci]["geoid"] == dep)
    assert any(s["id"] == "fr_transit_frequency" for s in web("sources.json"))


def test_gtfs_frequency_expansion(tmp_path):
    import zipfile
    from datetime import date
    from pipeline.sources.fr_transit_frequency import parse_feed

    path = tmp_path / "feed.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("calendar.txt", "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\ns1,0,0,1,0,0,0,0,20260101,20261231\n")
        z.writestr("trips.txt", "route_id,service_id,trip_id\nr1,s1,t1\n")
        z.writestr("stops.txt", "stop_id,stop_lat,stop_lon,location_type\na,48.0,2.0,0\nb,48.01,2.0,0\n")
        z.writestr("stop_times.txt", "trip_id,arrival_time,departure_time,stop_id,stop_sequence\nt1,08:00:00,08:00:00,a,1\nt1,08:05:00,08:05:00,b,2\n")
        z.writestr("frequencies.txt", "trip_id,start_time,end_time,headway_secs,exact_times\nt1,08:00:00,09:00:00,600,1\n")
    with zipfile.ZipFile(path) as z:
        rows, stats, _ = parse_feed(z, {"metadata": {}, "slug": "test", "kind": "supplement"}, date(2026, 12, 9))
    assert stats["frequency_expanded_trips"] == 6 and stats["stop_calls"] == 12
    assert sum(r["calls"] for r in rows) == 12


def test_public_gtfs_url_validation():
    import pytest
    from pipeline.core.fetch import UnsafeURLError, validate_public_https_url

    for url in ("http://example.com/feed.zip", "https://127.0.0.1/feed.zip", "https://user@example.com/feed.zip", "https://[::1]/feed.zip"):
        with pytest.raises(UnsafeURLError):
            validate_public_https_url(url)


def test_water_circular_contract():
    data = web("water_circular.json")
    assert data["sources"] == ["fr_water_services", "fr_water_quality", "fr_circular_economy"]
    assert len(data["lenses"]) == 13
    by_id = {l["id"]: l for l in data["lenses"]}
    assert {"drinking_service_price", "wastewater_treatment_compliance", "drinking_water_limit_compliance", "recycling_center_density", "repair_service_density"} <= set(by_id)
    for lens_id in ("microbial_water_compliance", "physicochemical_water_compliance", "water_network_efficiency", "sewer_connection_rate", "wastewater_treatment_compliance", "drinking_water_limit_compliance", "drinking_water_full_compliance"):
        vals = [v for v in by_id[lens_id]["values"] if v is not None]
        assert len(vals) > 2500 and all(0 <= v <= 1 for v in vals)
    price = [v for v in by_id["drinking_service_price"]["values"] if v is not None]
    assert 1 < min(price) < max(price) < 5
    assert data["quality_samples"] > 200000 and data["matched_quality_communes"] > 30000
    assert data["matched_recycling_communes"] > 4000
    grid_size = len(web("world.json")["owner"])
    assert all(len(lens["values"]) == grid_size for lens in data["lenses"])


def test_risk_depth_contract():
    data = web("risk_depth.json")
    assert data["sources"] == ["fr_noise", "fr_air_quality", "fr_risk_perimeters"]
    assert len(data["lenses"]) == 8
    by_id = {l["id"]: l for l in data["lenses"]}
    assert {"industrial_risk_perimeter", "road_noise_exposure", "intense_road_noise", "rail_noise_exposure", "intense_rail_noise", "nitrogen_dioxide", "fine_particles", "coarse_particles"} == set(by_id)
    for lens_id in ("road_noise_exposure", "intense_road_noise", "rail_noise_exposure", "intense_rail_noise", "industrial_risk_perimeter"):
        vals = [v for v in by_id[lens_id]["values"] if v is not None]
        assert len(vals) > 2500 and len([v for v in vals if v]) > 40 and max(vals) < 1
    for lens_id in ("nitrogen_dioxide", "fine_particles", "coarse_particles"):
        vals = [v for v in by_id[lens_id]["values"] if v is not None]
        assert len(vals) > 2500 and max(vals) > 8
    assert data["noise_polygon_count"] > 200000 and data["noise_area_km2"] > 1000
    assert data["noise_missing_departments"] == ["75", "92", "93", "94"]
    grid_size = len(web("world.json")["owner"])
    assert all(len(lens["values"]) == grid_size for lens in data["lenses"])


def test_brownfields_contract():
    data = web("brownfields.json")
    assert [l["id"] for l in data["lenses"]] == ["brownfield_sites", "brownfield_land", "brownfield_without_project"]
    assert data["inventory_rows"] > 25000
    for lens in data["lenses"]:
        vals = lens["values"]
        assert sum(v is not None for v in vals) > 1500
        assert max(v or 0 for v in vals) > 0


def test_environment_depth_contract():
    data = web("environment_depth.json")
    assert data["sources"] == ["fr_land_consumption", "fr_corine"]
    assert len(data["lenses"]) == 6
    by_id = {l["id"]: l for l in data["lenses"]}
    assert {"land_consumption_per_capita", "land_consumption", "recent_land_consumption", "housing_land_consumption", "wetland_cover", "natural_land_cover"} == set(by_id)
    vals = [v for v in by_id["land_consumption_per_capita"]["values"] if v is not None]
    assert len(vals) > 3000 and sum(vals) / len(vals) > 5 and max(vals) > 100
    assert data["matched_land_consumption_communes"] > 30000
    grid_size = len(web("world.json")["owner"])
    assert all(len(lens["values"]) == grid_size for lens in data["lenses"])


def test_functional_geographies_contract():
    basins = web("living_basins.json")
    zones = web("employment_zones.json")
    assert len(basins["geographies"]) > 1600 and len(zones["geographies"]) > 280
    assert basins["matched_communes"] > 34000 and zones["matched_communes"] > 34000
    columns = basins["columns"]
    assert columns == zones["columns"]
    assert {"code", "name", "population", "x", "y", "density", "home_price", "mobility"} <= set(columns)
    assert all(len(row) == len(columns) for row in basins["geographies"][:50] + zones["geographies"][:50])
    assert sum(row[2] for row in zones["geographies"]) > 65000000


def test_trust_report_contract():
    trust = web("trust.json")
    assert trust["version"] == 1
    assert trust["summary"]["sources"] == len(web("sources.json"))
    world = web("world.json")
    assert trust["summary"]["grid_cells"] == len(world["owner"])
    assert trust["summary"]["owned_cells"] == sum(o >= 0 for o in world["owner"])
    assert trust["summary"]["lenses"] >= 160 and trust["summary"]["valid_lens_shapes"] == trust["summary"]["lenses"]
    assert not trust["summary"]["duplicate_lens_ids"]
    assert all(s["status"] in {"fresh", "attention", "due", "unknown"} for s in trust["sources"])
    assert all(s["refresh_cadence_days"] > 0 and (s["age_days"] is None or s["age_days"] >= 0) for s in trust["sources"])
    layers = {l["id"]: l for l in trust["layers"] if l.get("shape") == "ok"}
    assert {"density", "transit_frequency", "forest"} <= set(layers)
    assert all(0 <= l["coverage"] <= 1 for l in layers.values())
    assert layers["forest"]["metropolitan_coverage"] > 0.9
    assert trust["reproducibility"]["source_fingerprint"]


def test_i18n_contract():
    translations = web("i18n_fr.json")
    assert len(translations) > 1500
    for key in ("Share", "Lenses", "Choose a lens", "Search lenses, sources or years…", "no data"):
        assert translations.get(key) and translations[key] != key
    assert translations.get("Terrain") == "Terrain"
    assert translations["Lenses"] == "Couches"
    assert translations["no data"] == "aucune donnée"
    lens_count = 0
    for path in (ROOT / "web" / "data").glob("*.json"):
        if path.name.startswith("i18n_"):
            continue
        try:
            data = json.loads(path.read_text())
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        for lens in data.get("lenses", []):
            lens_count += 1
            assert lens["name"] in translations
            if lens.get("description"):
                assert lens["description"] in translations
        for group in data.get("groups", []):
            if isinstance(group, dict) and group.get("name"):
                assert group["name"] in translations
        if isinstance(data.get("group"), dict) and data["group"].get("name"):
            assert data["group"]["name"] in translations
    assert lens_count >= 249


def test_election_2027_contract():
    data = web("election_2027.json")
    candidates = data["candidates"]
    assert len(candidates) >= 45
    assert all(c["status"] in {"declare", "pressenti", "officiel"} for c in candidates)
    assert [c["sortName"] for c in candidates] == sorted(c["sortName"] for c in candidates)
    themes = {t["key"] for t in data["themes"]}
    assert len(themes) == 17
    measures = [m for c in candidates for m in c["measures"]]
    assert len(measures) >= 1500
    assert all(m["themeKey"] in themes and m["sourceIds"] for m in measures)
    source_ids = set(data["sources"])
    assert all(sid in source_ids for m in measures for sid in m["sourceIds"])
    assert len(data["polls"]) >= 50
    assert all(p.get("sampleSize") and p.get("fieldworkStart") and p.get("fieldworkEnd") for p in data["polls"])
    assert all(p.get("noticeUrl") or p.get("reportUrl") for p in data["polls"])
    assert data["sponsorships"]["status"] == "awaiting_official_2027_feed"
    ref = data["sponsorships"]["reference2022"]
    arthaud = next(r for r in ref if r["candidate"] == "ARTHAUD Nathalie")
    assert arthaud["sponsorships"] >= 500 and arthaud["departments"] >= 30
    assert len(data["themeContext"]) == 17
    assert any(rule.startswith("Campaign measures are national") for rule in data["editorialRules"])


def test_road_safety_contract():
    data = web("road_safety.json")
    assert data["sources"] == ["fr_road_accidents"] and len(data["lenses"]) == 7
    assert data["accident_rows"] > 50000 and data["unmatched_rows"] < 100
    ids = {l["id"] for l in data["lenses"]}
    assert ids == {"injury_accidents", "serious_road_casualties", "road_deaths", "road_casualty_severity", "night_accident_share", "urban_accident_share", "intersection_accident_share"}
    deaths = [v for v in next(l for l in data["lenses"] if l["id"] == "road_deaths")["values"] if v is not None]
    assert len(deaths) > 3000 and max(deaths) < 1000


def test_education_depth_contract():
    data = web("education_depth.json")
    assert data["sources"] == ["fr_education_ips"] and len(data["lenses"]) == 3
    assert data["school_rows"] > 6000 and data["matched_school_rows"] > 6000
    ids = {l["id"] for l in data["lenses"]}
    assert ids == {"school_ips", "school_low_ips_share", "school_private_public_ips_gap"}
    vals = [v for v in next(l for l in data["lenses"] if l["id"] == "school_ips")["values"] if v is not None]
    assert len(vals) > 2500 and 70 < sum(vals) / len(vals) < 130


def test_hazard_depth_contract():
    data = web("hazard_depth.json")
    assert data["sources"] == ["fr_hazards"] and len(data["lenses"]) == 4
    assert data["matched_communes"] > 20000
    ids = {l["id"] for l in data["lenses"]}
    assert ids == {"catnat_recognitions", "catnat_flood", "catnat_drought", "catnat_ground"}
    assert sum(v is not None for v in data["lenses"][0]["values"]) > 3000


def test_lycee_outcomes_contract():
    data=web("lycee_outcomes.json");assert data["sources"]==["fr_lycee_outcomes"] and len(data["lenses"])==4 and data["matched_school_rows"]>1500
    rates=[v for lens in data["lenses"] if lens["format"]=="pct" for v in lens["values"] if v is not None]
    assert rates and max(rates)<=1


def test_lycee_pro_outcomes_contract():
    data=web("lycee_pro_outcomes.json");assert data["sources"]==["fr_lycee_pro_outcomes"] and len(data["lenses"])==4 and data["matched_school_rows"]>1000
    rates=[v for lens in data["lenses"] if lens["format"]=="pct" for v in lens["values"] if v is not None]
    assert rates and max(rates)<=1


def test_election_geography_contract():
    data = web("election_geography.json")
    lenses = {l["id"]: l for l in data["lenses"]}
    years = sorted(k.rsplit("_", 1)[-1] for k in lenses if k.startswith("first_round_leader_"))
    assert len(lenses) == 9 * len(years) + 15  # first-round rows plus five second-round rows per year and two change rows
    leader = lenses["first_round_leader_2022"]
    assert leader["format"] == "category" and len(leader["categories"]) == 12
    assert sum(v is not None for v in leader["values"]) > 3000
    shares = [l for k, l in lenses.items() if k.startswith("first_round_2022_") and k != "first_round_leader_2022"]
    assert len(shares) == 12
    for lens in shares:
        vals = [v for v in lens["values"] if v is not None]
        assert len(vals) > 3000 and max(vals) < 0.8
    change = lenses["first_round_turnout_change"]["values"]
    assert any(v is not None and v < 0 for v in change)
    winner = lenses["second_round_winner_2022"]
    assert winner["format"] == "category" and [c["name"] for c in winner["categories"]] == ["Emmanuel Macron", "Marine Le Pen"]
    assert sum(v is not None for v in winner["values"]) > 3000
    macron = [v for v in lenses["second_round_macron_2022"]["values"] if v is not None]
    le_pen = [v for v in lenses["second_round_le_pen_2022"]["values"] if v is not None]
    assert len(macron) == len(le_pen) > 3000
    assert 0.45 < sum(macron) / len(macron) < 0.75
    assert any(v is not None and v != 0 for v in lenses["second_round_macron_change"]["values"])


def test_election_ux_contract():
    view = (ROOT / "web" / "js" / "ext" / "advisors" / "views" / "election2027.js").read_text()
    advisors = (ROOT / "web" / "js" / "ext" / "advisors" / "index.js").read_text()
    assert "btn-election2027" in advisors and "switchTo(\"election2027\")" in advisors
    assert "blackoutInfo" in view and "publishedAt < blackout.start" in view
    assert "lensPercentile" in view and "higher than" in view
    assert "Historical election results here" in view and "second_round_macron_change" in view
    assert "data-compare" in view and "compareIds.length < 4" in view


def test_election_activation_fixtures(tmp_path):
    from pipeline.build.election_2027 import normalize_sponsorship_rows
    from pipeline.build.election_geography import slug_name
    from pipeline.sources.fr_elections import FrenchElections

    rows = [
        {"Candidat": "ALPHA A", "Departement": "01", "DatePublication": "2027-02-01"},
        {"Candidat": "ALPHA A", "Departement": "01", "DatePublication": "2027-02-03"},
        {"Candidat": "ALPHA A", "Departement": "971", "DatePublication": "2027-02-04"},
    ]
    norm = normalize_sponsorship_rows(rows)
    assert norm == [{"candidate": "ALPHA A", "sponsorships": 3, "departments": 2, "latestPublication": "2027-02-04"}]
    assert slug_name("MÉLENCHON") == "melenchon"
    assert slug_name("DUPONT-AIGNAN") == "dupont_aignan"

    vals = [""] * 28
    vals[0], vals[2] = "01", "001"
    vals[5], vals[6], vals[8], vals[16] = "100", "30", "70", "65"
    vals[21], vals[23] = "ALPHA", "40"
    path = tmp_path / "synthetic-2027.txt"
    path.write_text(";".join(vals) + "\n", encoding="cp1252")
    parsed = FrenchElections().process_first_round_text(path)
    assert parsed["01001"]["valid"] == 65 and parsed["01001"]["candidates"] == {"ALPHA": 40}

    latest = "2027"
    lens = lambda lid: {"id": lid, "categories": [{"name": "A"}, {"name": "B"}], "values": [1] * 3001}
    doc = {"lenses": [lens("first_round_leader_2027"), lens("first_round_2027_alpha"), lens("first_round_2027_beta")]}
    (tmp_path / "election_geography.json").write_text(json.dumps(doc))
    from pipeline.build.election_geography import check
    assert check(tmp_path)[0][0] == "PASS"
    assert latest == "2027"


def test_election_refresh_operations_contract():
    workflow = Path(".github/workflows/election-refresh.yml").read_text()
    script = Path("scripts/refresh_election.sh").read_text()
    assert "actions/cache@v4" in workflow and "actions/cache/restore" not in workflow
    assert "data/raw/fr_presidential_2027" in workflow
    assert "python -m pipeline all" not in workflow
    assert "ref: main" in workflow
    assert "No substantive election data changes" in workflow
    assert "pipeline fetch fr_presidential_2027 --force" in script
    assert "CATALOG_SOURCE_IDS=fr_boundaries,fr_elections,fr_presidential_2027" in script
    assert "scripts/bootstrap_world_interim.py" in script
    assert os.access("scripts/refresh_election.sh", os.X_OK)
