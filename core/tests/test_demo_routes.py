import unittest

from core.station_graph import compute_route, load_stations


class DemoRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stations = load_stations()

    def test_all_requested_stations_have_position_routes(self):
        for code in ("DR", "DDR", "TNA", "PUNE", "MAS", "KOAA", "MTJ", "NDLS", "NGP", "GHY"):
            station = self.stations[code]
            with self.subTest(code=code):
                route = compute_route(
                    code, station["default_from_pf"], station["default_to_pf"],
                    from_position="rear", to_position="front", profile="lift_only",
                    stations_data=self.stations,
                )
                self.assertFalse(route["is_fallback_heuristic"])
                self.assertGreater(route["distance_m"], 0)
                self.assertTrue(route["shortest_path_ids"][0].endswith("_REAR"))
                self.assertTrue(route["shortest_path_ids"][-1].endswith("_FRONT"))
                edges = {e["id"]: e for e in station["edges"]}
                if route["step_free_fallback_used"]:
                    self.assertFalse(route["uses_step_free_only"])
                else:
                    self.assertTrue(all(edges[e]["step_free"] for e in route["shortest_path_edges"]))

    def test_position_changes_same_platform_distance(self):
        middle = compute_route("DDR", "2", "2", stations_data=self.stations)
        rear = compute_route("DDR", "2", "2", from_position="rear",
                             to_position="front", stations_data=self.stations)
        self.assertGreater(rear["mu_buf_min"], middle["mu_buf_min"])

    def test_invalid_position_rejected(self):
        with self.assertRaises(ValueError):
            compute_route("DDR", "2", "6", from_position="unknown", stations_data=self.stations)


if __name__ == "__main__":
    unittest.main()
