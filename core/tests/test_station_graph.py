import unittest
from pathlib import Path

from core.station_graph import compute_route, load_stations, normalize_profile


class TestStationGraph(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # These tests cover the original three curated illustrative graphs.
        cls.stations = load_stations(Path(__file__).resolve().parents[2] / "data" / "stations.json")

    def test_all_three_demo_hubs_loaded(self):
        self.assertTrue({"NDLS", "CNB", "PRYJ"}.issubset(self.stations))
        for code, st in self.stations.items():
            self.assertTrue(st["is_illustrative"], f"{code} must be marked illustrative")
            self.assertGreaterEqual(len(st["nodes"]), 10)
            self.assertGreaterEqual(len(st["edges"]), 10)

    def test_profile_flip_reroutes_step_free_on_all_hubs(self):
        for code in ("NDLS", "CNB", "PRYJ"):
            st = self.stations[code]
            from_pf = st["default_from_pf"]
            to_pf = st["default_to_pf"]

            solo = compute_route(code, from_pf, to_pf, profile="solo", stations_data=self.stations, fog_level="dense")
            lift = compute_route(code, from_pf, to_pf, profile="lift_only", stations_data=self.stations, fog_level="dense")
            heavy = compute_route(code, from_pf, to_pf, profile="heavy_luggage", stations_data=self.stations, fog_level="dense")
            senior = compute_route(code, from_pf, to_pf, profile="senior", stations_data=self.stations, fog_level="dense")

            self.assertFalse(solo["is_fallback_heuristic"])
            self.assertFalse(lift["is_fallback_heuristic"])
            self.assertNotEqual(solo["shortest_path_ids"], lift["shortest_path_ids"], f"{code} must flip route for lift_only")
            self.assertTrue(lift["dimmed_edge_ids"], f"{code} must dim stairs edges for lift_only")
            self.assertGreater(lift["mu_buf_min"], solo["mu_buf_min"])
            self.assertGreater(heavy["mu_buf_min"], solo["mu_buf_min"])
            self.assertGreater(senior["mu_buf_min"], lift["mu_buf_min"])

            # Verify zero non-step-free edges exist on step-free routes
            edges_by_id = {e["id"]: e for e in st["edges"]}
            for eid in lift["shortest_path_edges"]:
                self.assertTrue(edges_by_id[eid]["step_free"], f"Non-step-free edge {eid} used in lift_only at {code}")

    def test_platform_change_inflates_buffer(self):
        near = compute_route("NDLS", "2", "6", profile="solo", stations_data=self.stations)
        far = compute_route("NDLS", "2", "12", profile="solo", stations_data=self.stations)
        self.assertGreater(far["raw_walk_min"], near["raw_walk_min"])
        self.assertGreater(far["mu_buf_min"], near["mu_buf_min"])
        self.assertGreater(len(far["shortest_path_ids"]), len(near["shortest_path_ids"]))

    def test_same_platform_shortcut(self):
        same = compute_route("NDLS", "6", "6", profile="lift_only", stations_data=self.stations)
        self.assertEqual(same["shortest_path_ids"], ["PF6"])
        self.assertEqual(same["shortest_path_edges"], [])
        self.assertEqual(same["transfer_ease_score"], 1.0)
        self.assertFalse(same["is_fallback_heuristic"])

    def test_unmapped_station_heuristics(self):
        same = compute_route("BPL", "2", "2", profile="solo", stations_data=self.stations)
        adj = compute_route("BPL", "2", "4", profile="solo", stations_data=self.stations)
        far = compute_route("BPL", "1", "8", profile="solo", stations_data=self.stations)

        self.assertTrue(same["is_fallback_heuristic"])
        self.assertEqual(same["heuristic_type"], "same_platform")
        self.assertEqual(adj["heuristic_type"], "adjacent_fob")
        self.assertEqual(far["heuristic_type"], "far_fob")
        self.assertLess(same["mu_buf_min"], adj["mu_buf_min"])
        self.assertLess(adj["mu_buf_min"], far["mu_buf_min"])
        self.assertIn("coming soon", same["schematic_note"].lower())

    def test_first_time_familiarity_adds_cushion(self):
        fam = compute_route("CNB", "2", "6", profile="solo", familiar=True, stations_data=self.stations)
        first = compute_route("CNB", "2", "6", profile="solo", familiar=False, stations_data=self.stations)
        self.assertAlmostEqual(first["mu_buf_min"] - fam["mu_buf_min"], 2.5, places=1)
        self.assertGreater(first["sigma_buf_min"], fam["sigma_buf_min"])

    def test_profile_aliases(self):
        self.assertEqual(normalize_profile("Step-Free"), "lift_only")
        self.assertEqual(normalize_profile("heavy bag"), "heavy_luggage")
        self.assertEqual(normalize_profile("elderly"), "senior")
        self.assertEqual(normalize_profile("unknown"), "solo")


if __name__ == "__main__":
    unittest.main()
