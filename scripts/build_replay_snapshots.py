"""Refresh the offline Replay Lab snapshots from the Python decision engine."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.decision_engine import run_replay
from core.fallbacks import load_trains_seed


def main():
    trains = load_trains_seed()
    snapshots = {}
    for path in sorted((ROOT / "data/scenarios").glob("*.json")):
        scenario = json.loads(path.read_text(encoding="utf-8"))
        snapshots[scenario["scenario_id"]] = {
            profile: run_replay(scenario, profile=profile, trains_data=trains)
            for profile in ("solo", "heavy_luggage", "senior", "lift_only")
        }
    target = ROOT / "frontend/src/replay/mockReplayData.js"
    target.write_text("export const replaySnapshots = " + json.dumps(snapshots, indent=2) + ";\n",
                      encoding="utf-8")
    print(f"Updated {target}")


if __name__ == "__main__":
    main()
