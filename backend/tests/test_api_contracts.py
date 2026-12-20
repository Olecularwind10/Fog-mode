import json
from pathlib import Path
import unittest
from unittest.mock import patch

from backend.dist_lambda.handlers import read_api, register_trip, replay_run
from backend.dist_lambda.contracts import PROFILES, SCENARIOS


def response(handler, body):
    result = handler.lambda_handler({"body": json.dumps(body)}, None)
    return result["statusCode"], json.loads(result["body"])


class ContractTests(unittest.TestCase):
    def test_offline_snapshots_match_api(self):
        path = Path(__file__).resolve().parents[2] / "frontend/src/replay/mockReplayData.js"
        source = path.read_text(encoding="utf-8").strip()
        snapshots = json.loads(source.removeprefix("export const replaySnapshots = ").removesuffix(";"))
        for scenario in SCENARIOS:
            for profile in PROFILES:
                status, data = response(replay_run, {"scenario_id": scenario, "profile": profile})
                self.assertEqual(status, 200)
                self.assertEqual(data, snapshots[scenario][profile], (scenario, profile))

    def test_replay_contract(self):
        for scenario in SCENARIOS:
            for profile in PROFILES:
                status, data = response(replay_run, {"scenario_id": scenario, "profile": profile})
                self.assertEqual(status, 200)
                self.assertTrue(data["station_code"])
                self.assertTrue(data["train1_no"])
                self.assertTrue(data["walk_route"]["nodes"])
                self.assertEqual(len(data["fog_mode_results"]), len(data["naive_results"]))
                self.assertIn("eta_1_min", data["fog_mode_results"][0])
                self.assertIn("state", data["fog_mode_results"][0])

    def test_replay_override_and_validation(self):
        status, data = response(replay_run, {"scenario_id": "dense_fog_dropout",
                                             "platform_override": "8", "profile": "senior"})
        self.assertEqual(status, 200)
        self.assertEqual(data["to_pf"], "8")
        self.assertEqual(response(replay_run, {"scenario_id": "missing"})[0], 404)
        self.assertEqual(response(replay_run, {"scenario_id": "dense_fog_dropout", "profile": "bad"})[0], 400)

    def test_station_map_contract(self):
        result = read_api.lambda_handler({"rawPath": "/stations/DR/map", "queryStringParameters": {
            "from_pf": "8", "to_pf": "12", "profile": "senior",
            "from_position": "front", "to_position": "rear"}}, None)
        route = json.loads(result["body"])
        self.assertEqual(result["statusCode"], 200)
        self.assertEqual((route["from_position"], route["to_position"]), ("front", "rear"))
        self.assertTrue(route["nodes"])
        self.assertGreater(route["mu_buf_min"], 0)

    def test_trip_registration_contract(self):
        class Table:
            def __init__(self):
                self.items = []

            def put_item(self, Item):
                self.items.append(Item)

            def get_item(self, **kwargs):
                return {}

        tables = {}
        def table(name):
            return tables.setdefault(name, Table())

        with patch.object(register_trip, "get_table", side_effect=table), \
             patch.object(register_trip, "env", side_effect=lambda name, default=None: default or ""):
            status, data = response(register_trip, {
                "transfer_station": "DR", "leg1_train": "12124", "leg2_train": "11007",
                "journey_date": "2026-12-20", "scheduled_arr_epoch": 1797760920,
                "leg2_dep_epoch": 1797762000, "from_pf": "8", "to_pf": "12",
                "from_position": "front", "to_position": "rear", "profile": "heavy_luggage",
                "mode": "sim", "scenario_id": "dense_fog_dropout"})
        self.assertEqual(status, 201, data)
        self.assertIn("p_miss", data)
        saved = tables["TRIPS_TABLE"].items[0]
        self.assertEqual(saved["from_position"], "front")
        self.assertTrue(saved["simulation_ticks"])
        self.assertIn("p_miss", saved)


if __name__ == "__main__":
    unittest.main()
