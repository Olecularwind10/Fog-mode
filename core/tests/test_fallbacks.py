import unittest

from core.fallbacks import find_and_rank_fallbacks, load_trains_seed, summarize_fallback_gap
from core.station_graph import load_stations


class TestFallbacks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stations = load_stations()
        cls.trains = load_trains_seed()

    def test_cnb_to_pnbe_finds_ranked_backup(self):
        res = find_and_rank_fallbacks(
            transfer_station="CNB",
            leg1_mu_arr_min=1326.0,  # 22:06 (missed 12310 @ 21:57)
            leg1_sigma_eff_min=5.5,
            leg2_train_no="12310",
            destination_code="PNBE",
            trains_seed=self.trains,
            stations_data=self.stations,
            profile="solo",
            from_pf="2",
            leg2_sched_dep_min=1317.0,
        )
        self.assertGreaterEqual(len(res["fallbacks"]), 1)
        top = res["fallbacks"][0]
        self.assertEqual(top["train_no"], "12394")  # Sampoorna Kranti @ 22:30
        self.assertGreater(top["catch_prob"], 0.85)
        self.assertNotEqual(top["train_no"], "12310")

    def test_pryj_to_hwh_ranks_multiple_backups_descending(self):
        res = find_and_rank_fallbacks(
            transfer_station="PRYJ",
            leg1_mu_arr_min=1445.0,  # 00:05+1 (missed 12302 @ 23:45)
            leg1_sigma_eff_min=6.0,
            leg2_train_no="12302",
            destination_code="HWH",
            trains_seed=self.trains,
            stations_data=self.stations,
            profile="lift_only",
            from_pf="4",
            leg2_sched_dep_min=1425.0,
        )
        self.assertGreaterEqual(len(res["fallbacks"]), 2)
        scores = [f["rank_score"] for f in res["fallbacks"]]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertTrue(all(f["is_step_free"] for f in res["fallbacks"]))

    def test_fallback_gap_summary(self):
        self.assertTrue(summarize_fallback_gap(None)["is_last_train"])
        self.assertIn("tightened", summarize_fallback_gap(210)["urgency_note"].lower())
        self.assertIn("relaxed", summarize_fallback_gap(15)["urgency_note"].lower())


if __name__ == "__main__":
    unittest.main()
