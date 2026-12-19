"""Fetch nearby OSM station features for review. Run manually, sparingly.

OSM data © OpenStreetMap contributors, ODbL. Features are not a verified
pedestrian network. No automatic lift or connectivity inference is made.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

STATIONS = {
    "DR": (19.018, 72.842), "TNA": (19.186, 72.975),
    "PUNE": (18.528, 73.874), "MAS": (13.082, 80.275),
    "KOAA": (22.60127, 88.38414), "MTJ": (27.4781, 77.6722),
    "NDLS": (28.642, 77.220), "NGP": (21.153, 79.088),
    "GHY": (26.1821, 91.7504),
}
ENDPOINTS = [
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
OUT = Path(__file__).resolve().parent.parent / "data" / "osm"


def fetch(lat, lon):
    bbox = f"{lat-.004},{lon-.005},{lat+.004},{lon+.005}"
    query = f"""[out:json][timeout:35];
    (nwr["railway"="platform"]({bbox});
     nwr["public_transport"="platform"]({bbox});
     nwr["highway"~"^(footway|steps|elevator|path)$"]({bbox});
     nwr["bridge"="yes"]["highway"]({bbox});
     nwr["railway"="station"]({bbox});
     nwr["indoor"]({bbox}););
    out geom;"""
    errors = []
    for endpoint in ENDPOINTS:
        url = endpoint + "?" + urllib.parse.urlencode({"data": query})
        req = urllib.request.Request(url, headers={"User-Agent": "FogModeStationResearch/0.1"})
        try:
            with urllib.request.urlopen(req, timeout=55) as response:
                result = json.load(response)
            if not result.get("elements") or result.get("remark"):
                raise ValueError(result.get("remark", "Invalid Overpass response"))
            return result
        except (OSError, ValueError) as exc:
            errors.append(str(exc))
    raise RuntimeError("; ".join(errors))


if __name__ == "__main__":
    import sys
    OUT.mkdir(parents=True, exist_ok=True)
    for code in (sys.argv[1:] or STATIONS):
        try:
            result = fetch(*STATIONS[code])
            (OUT / f"{code}.json").write_text(json.dumps(result, separators=(",", ":")), encoding="utf-8")
            print(code, len(result["elements"]), "features", flush=True)
        except RuntimeError as exc:
            print(code, "FAILED", exc, flush=True)
        time.sleep(3)
