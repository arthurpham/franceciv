import json

import pytest

from pipeline.build import time_dimension
from pipeline.core.paths import WEB_DATA
from pipeline.sources.fr_schools import FILE, FrenchSchools


def test_short_school_export_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(FrenchSchools, "raw_dir", property(lambda self: tmp_path))
    (tmp_path / FILE).write_text("code_departement;type_etablissement;etat\n001;Ecole;OUVERT\n")
    with pytest.raises(ValueError, match="Incomplete school directory"):
        FrenchSchools().process()


def test_adaptive_housing_history(tmp_path):
    (tmp_path / "world.json").symlink_to(WEB_DATA / "world.json")
    data = json.loads((WEB_DATA / "time.json").read_text())
    price = next(lens["time"] for lens in data["lenses"] if lens["id"] == "housing_price_history")
    data["methodology"]["housing_price_method"] = "adaptive-price-floor"
    data["methodology"]["housing_price_years"] = price["years"] = list(range(2014, 2026))
    for year in range(2014, 2021):
        price["series"][str(year)] = list(price["series"]["2021"])
    for value in (300, 299):
        price["series"]["2014"][0] = value
        (tmp_path / "time.json").write_text(json.dumps(data))
        if value == 300:
            time_dimension.check(tmp_path)
        else:
            with pytest.raises(AssertionError):
                time_dimension.check(tmp_path)
