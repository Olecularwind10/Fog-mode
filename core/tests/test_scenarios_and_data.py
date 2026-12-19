import ast
import json
from pathlib import Path
import unittest

from core.decision_engine import load_scenarios, run_replay
from core.fallbacks import load_trains_seed
from core.station_graph import load_stations

ROOT = Path(__file__).resolve().parent.parent.parent
CORE_DIR = ROOT / "core"
DATA_DIR = ROOT / "data"


class TestScenariosAndData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stations = load_stations()
        cls.trains = load_trains_seed()
        cls.scenarios = load_scenarios()

    def test_zero_boto3_in_core(self):
        forbidden = {"boto3", "botocore", "pandas", "numpy", "scipy", "requests"}
        for py_file in CORE_DIR.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertNotIn(top, forbidden, f"Forbidden import {top} in {py_file}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    top = node.module.split(".")[0]
                    self.assertNotIn(top, forbidden, f"Forbidden import {top} in {py_file}")

    def test_presets_reference_valid_trains_and_stations(self):
        with (DATA_DIR / "presets.json").open("r", encoding="utf-8") as fh:
            presets = json.load(fh)
        train_nos = {t["train_no"] for t in self.trains["trains"]}
        for p in presets["trip_presets"]:
            self.assertIn(p["transfer_station"], self.stations)
            self.assertIn(p["train1_no"], train_nos)
            self.assertIn(p["train2_no"], train_nos)
        for sc in presets["demo_scenarios"]:
            self.assertIn(sc["scenario_id"], self.scenarios)

    def test_train_seed_size_and_delay_stats(self):
        n = len(self.trains["trains"])
        self.assertGreaterEqual(n, 15)
        self.assertLessEqual(n, 30)
        self.assertGreaterEqual(len(self.trains["delay_stats"]), 20)

    def test_four_scenarios_match_readme_story(self):
        self.assertEqual(
            set(self.scenarios.keys()),
            {"dense_fog_dropout", "noisy_flapping", "false_alarm_recovery", "confirmed_miss"},
        )

        # 1. Dense Fog + Signal Dropout -> FEED_STALE + widening sigma_eff
        r_drop = run_replay(
            self.scenarios["dense_fog_dropout"],
            stations_data=self.stations,
            trains_data=self.trains,
        )
        self.assertTrue(r_drop["summary"]["feed_stale_triggered"])
        sigmas = [e["sigma_eff"] for e in r_drop["fog_mode_results"]]
        self.assertGreater(max(sigmas), min(sigmas) + 3.0)
        stale_alerts = sum(
            1 for e in r_drop["fog_mode_results"] if "FEED_STALE" in e["triggered_alerts"]
        )
        self.assertEqual(stale_alerts, 1, "FEED_STALE must fire exactly once per dropout episode")

        # 2. Noisy Flapping -> Dramatic Proof of Silence vs Naive
        r_flap = run_replay(
            self.scenarios["noisy_flapping"],
            stations_data=self.stations,
            trains_data=self.trains,
        )
        self.assertGreaterEqual(r_flap["summary"]["naive_alerts_sent"], 6)
        self.assertLessEqual(r_flap["summary"]["fog_mode_alerts_sent"], 2)
        self.assertGreater(r_flap["summary"]["fog_mode_suppressed"], 0)

        # 3. False Alarm Recovery -> single AT_RISK + single RECOVERED
        r_rec = run_replay(
            self.scenarios["false_alarm_recovery"],
            stations_data=self.stations,
            trains_data=self.trains,
        )
        alert_types = [e["alert_type"] for e in r_rec["fog_mode_results"] if e["alert_sent"]]
        self.assertIn("AT_RISK", alert_types)
        self.assertIn("RECOVERED", alert_types)
        self.assertEqual(alert_types.count("RECOVERED"), 1)
        self.assertEqual(r_rec["summary"]["final_state"], "WATCHING")

        # 4. Confirmed Miss -> terminal MISSED + ranked fallbacks attached
        r_miss = run_replay(
            self.scenarios["confirmed_miss"],
            stations_data=self.stations,
            trains_data=self.trains,
        )
        self.assertEqual(r_miss["summary"]["final_state"], "MISSED")
        self.assertGreaterEqual(len(r_miss["fallbacks"]), 1)
        self.assertIsNone(r_miss["fog_mode_results"][-1]["next_poll_min"])

    def test_replay_platform_override_changes_walk_route(self):
        sc = self.scenarios["noisy_flapping"]
        base = run_replay(sc, profile="solo", stations_data=self.stations, trains_data=self.trains)
        changed = run_replay(
            sc,
            profile="lift_only",
            platform_override={"from_pf": "2", "to_pf": "12"},
            stations_data=self.stations,
            trains_data=self.trains,
        )
        self.assertGreater(changed["walk_route"]["mu_buf_min"], base["walk_route"]["mu_buf_min"])
        self.assertEqual(changed["to_pf"], "12")


if __name__ == "__main__":
    unittest.main()
