import csv
import http.client
import urllib.error

from ..core import fetch
from ..core.insets import PARAMS, real_inverse_bounds
from ..core.source import Source, SourceInfo

# ETOPO1 (1 arc-minute) via NOAA ERDDAP, sampled every 2nd point (~4 km). The window covers the
# whole map rectangle (metropolitan France plus the margins into neighbouring countries and seas).
NOAA = "https://coastwatch.pfeg.noaa.gov"
MARINE_INSTITUTE = "https://erddap.marine.ie"
STRIDE = 2
LAT, LON = (39, 53), (-8, 13)
BOXES = {"metro": ((*LAT, *LON))}
BOXES.update({dep: tuple(round(v, 2) for v in (lambda b: (b[1], b[3], b[0], b[2]))(real_inverse_bounds(spec))) for dep, spec in PARAMS.items()})


def url_for(box, server=NOAA):
    lat0, lat1, lon0, lon1 = box
    return (
        f"{server}/erddap/griddap/etopo180.csv"
        f"?altitude%5B({lat0}):{STRIDE}:({lat1})%5D%5B({lon0}):{STRIDE}:({lon1})%5D"
    )


def filename(key, box):
    lat0, lat1, lon0, lon1 = box
    return f"etopo_{key}_lat{lat0}_{lat1}_lon{lon0}_{lon1}_stride{STRIDE}.csv"


class Etopo(Source):
    info = SourceInfo(
        id="etopo",
        title="ETOPO1 global relief model",
        publisher="NOAA National Centers for Environmental Information (via ERDDAP)",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="Public domain (U.S. Government work)",
        description="Land elevation and ocean depth, sampled every ~4 km. Each hex's relief (flat, hills, mountains, "
        "peaks) comes from the mean and roughness (standard deviation) of the land samples inside it.",
        used_for=["Relief (hills, mountains)", "Hill-shading", "Ocean depth"],
    )

    def fetch(self, force=False):
        # Both servers expose the same etopo180 grid. Keep using the working
        # server for subsequent windows instead of retrying an outage for each.
        primary, backup = NOAA, MARINE_INSTITUTE
        for key, box in BOXES.items():
            name = filename(key, box)
            try:
                fetch.download(self.id, url_for(box, primary), name, force=force, timeout=30, expect_binary=True)
            except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException,
                    fetch.UnexpectedContentError) as exc:
                print(f"    {primary} failed ({exc}), switching to {backup}")
                primary, backup = backup, primary
                fetch.download(self.id, url_for(box, primary), name, force=force, timeout=30, expect_binary=True)

    def process(self):
        lat, lon, alt = [], [], []
        files = []
        for key, box in BOXES.items():
            fn = filename(key, box)
            files.append(fn)
            with open(self.raw_dir / fn, newline="") as f:
                rows = csv.reader(f)
                next(rows), next(rows)  # header + units
                for la, lo, al in rows:
                    if al == "NaN":
                        continue
                    lat.append(round(float(la), 4))
                    lon.append(round(float(lo), 4))
                    alt.append(int(float(al)))
        return {
            "vintage": "ETOPO1, 1 arc-minute, sampled every ~4 km",
            "_files": files,
            "lat": lat,
            "lon": lon,
            "alt": alt,
        }
