"""Generate local chaos examples using the Python replay engine."""
from copy import deepcopy
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.decision_engine import run_replay
from core.fallbacks import load_trains_seed

PROFILES = ("solo", "heavy_luggage", "senior", "lift_only")
PLATFORMS = {"CNB": "8", "PRYJ": "9", "NDLS": "12"}
variants = {}
trains = load_trains_seed()
for path in sorted((ROOT / "data/scenarios").glob("*.json")):
    scenario = json.loads(path.read_text(encoding="utf-8"))
    platform = PLATFORMS[scenario["station_code"]]
    dropout = deepcopy(scenario)
    first = dropout["pings"][0]
    for ping in dropout["pings"][1:]:
        ping["is_confirmed_ping"] = False
        ping["delay_min"] = first["delay_min"]
        ping["stale_min"] = 15 + ping["time_min"] - first["time_min"]
    group = variants[scenario["scenario_id"]] = {}
    for profile in PROFILES:
        group[profile] = {}
        for label, source, override in (
            ("dropout", dropout, None),
            ("platform", scenario, {"to_pf": platform}),
            ("both", dropout, {"to_pf": platform}),
        ):
            result = run_replay(source, profile=profile, platform_override=override, trains_data=trains)
            group[profile][label] = {key: result[key] for key in (
                "from_pf", "to_pf", "walk_route", "fog_mode_results", "naive_results", "fallbacks", "summary"
            ) if key in result}
target = ROOT / "frontend/src/replay/replayVariants.json"
target.write_text(json.dumps(variants, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
print(f"Wrote {target} ({target.stat().st_size:,} bytes)")
