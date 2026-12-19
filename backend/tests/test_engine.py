import ast
from pathlib import Path
import unittest

from backend.engine import (
    compute_fallback_gap_min,
    compute_shortest_path,
    evaluate_naive,
    evaluate_poll,
    rank_fallbacks,
)


def base_trip(**overrides):
    trip = {
        "scheduled_arr_epoch": 100000.0,
        "leg2_dep_epoch": 100000.0 + 25 * 60,
        "mu_buf_min": 5.0,
        "sigma_buf_min": 2.0,
        "min_walk_min": 3.0,
        "last_confirmed_epoch": 0.0,
        "alert_state": "WATCHING",
    }
    trip.update(overrides)
    return trip


def ping(epoch, delay=0.0, **overrides):
    item = {
        "observed_at_epoch": float(epoch),
        "last_confirmed_epoch": float(epoch),
        "delay_min": float(delay),
        "confirmed": True,
    }
    item.update(overrides)
    return item


def station_graph():
    return {
        "station_code": "FOG",
        "is_illustrative": True,
        "layout_note": "Illustrative station schematic.",
        "nodes": [
            {"id": "PF 2", "type": "platform"},
            {"id": "FOB", "type": "bridge"},
            {"id": "Lift", "type": "lift"},
            {"id": "PF 6", "type": "platform"},
        ],
        "edges": [
            {"from": "PF 2", "to": "PF 6", "walk_min": 2.0, "step_free": False, "type": "stairs"},
            {"from": "PF 2", "to": "Lift", "walk_min": 3.0, "step_free": True, "type": "lift"},
            {"from": "Lift", "to": "PF 6", "walk_min": 4.0, "step_free": True, "type": "lift"},
        ],
    }


class EvaluatePollTests(unittest.TestCase):
    def test_fog_dropout_widens_uncertainty_and_stale_alert_is_once_per_episode(self):
        trip = base_trip(scheduled_arr_epoch=100000.0, leg2_dep_epoch=100000.0 + 60 * 60)
        fresh = evaluate_poll(trip, ping(100000))
        stale_ping = ping(101800, last_confirmed_epoch=100000)
        stale = evaluate_poll(fresh["updated_trip_state"], stale_ping)
        repeated = evaluate_poll(stale["updated_trip_state"], stale_ping)
        self.assertGreater(stale["sigma_eff"], fresh["sigma_eff"])
        self.assertEqual(stale["alert_type"], "FEED_STALE")
        self.assertEqual(stale["decision"], "SENT")
        self.assertIsNone(repeated["alert_type"])
        self.assertTrue(repeated["feed_stale"])
        reset = evaluate_poll(repeated["updated_trip_state"], ping(101860))
        self.assertFalse(reset["updated_trip_state"]["stale_alert_sent_episode"])
        next_episode = evaluate_poll(
            reset["updated_trip_state"],
            ping(103060, last_confirmed_epoch=101860),
        )
        self.assertEqual(next_episode["alert_type"], "FEED_STALE")

    def test_noisy_flapping_is_suppressed_relative_to_naive_rule(self):
        trip = base_trip(scheduled_arr_epoch=100000.0, leg2_dep_epoch=100000.0 + 4 * 60)
        fog_state = trip
        naive_state = trip
        fog_sent = 0
        naive_sent = 0
        saw_suppression = False
        for index, delay in enumerate((6, -6, 6, -6, 6, -6, 6, -6), 1):
            event = ping(index * 180, delay)
            fog = evaluate_poll(fog_state, event, station_buf={
                "mu_buf_min": 5.0, "sigma_buf_min": 2.0, "min_walk_min": 3.0,
            })
            naive = evaluate_naive(naive_state, event)
            fog_state = fog["updated_trip_state"]
            naive_state = naive["updated_naive_state"]
            fog_sent += fog["decision"] == "SENT"
            naive_sent += naive["alert_fired"]
            saw_suppression |= fog["decision"] in ("SUPPRESSED_HYSTERESIS", "SUPPRESSED_COOLDOWN")
        self.assertLess(fog_sent, naive_sent)
        self.assertTrue(saw_suppression)

    def test_two_poll_deescalation_emits_one_recovered_alert(self):
        trip = base_trip(leg2_dep_epoch=100000.0 + 14 * 60)
        risky = evaluate_poll(trip, ping(1000, 8))
        self.assertEqual(risky["alert_state"], "AT_RISK")
        first_low = evaluate_poll(risky["updated_trip_state"], ping(2000, -8))
        self.assertEqual(first_low["decision"], "SUPPRESSED_HYSTERESIS")
        self.assertEqual(first_low["alert_state"], "AT_RISK")
        second_low = evaluate_poll(first_low["updated_trip_state"], ping(3000, -8))
        self.assertEqual(second_low["alert_state"], "WATCHING")
        self.assertEqual(second_low["alert_type"], "RECOVERED")
        self.assertEqual(second_low["decision"], "SENT")
        self.assertNotEqual(
            evaluate_poll(second_low["updated_trip_state"], ping(4000, -8))["alert_type"],
            "RECOVERED",
        )

    def test_confirmed_miss_is_terminal(self):
        trip = base_trip(leg2_dep_epoch=100500.0, min_walk_min=4.0)
        missed = evaluate_poll(trip, ping(100000, 0, arrival_confirmed=True, actual_arr_epoch=100300))
        self.assertEqual(missed["alert_state"], "MISSED")
        self.assertIsNone(missed["next_poll_seconds"])
        following = evaluate_poll(missed["updated_trip_state"], ping(100400))
        self.assertEqual(following["decision"], "NO_ACTION")
        self.assertIsNone(following["next_poll_seconds"])

    def test_consequence_and_cautious_thresholds(self):
        balanced_wide_gap = evaluate_poll(
            base_trip(), ping(0), fallback_gap_min=180,
        )
        balanced_short_gap = evaluate_poll(
            base_trip(), ping(0), fallback_gap_min=10,
        )
        cautious_wide_gap = evaluate_poll(
            base_trip(), ping(0), transfer_profile="cautious", fallback_gap_min=180,
        )
        self.assertAlmostEqual(balanced_wide_gap["at_risk_threshold"], 0.27)
        self.assertAlmostEqual(balanced_short_gap["at_risk_threshold"], 0.43)
        self.assertAlmostEqual(cautious_wide_gap["at_risk_threshold"], 0.22)

    def test_velocity_is_capped_and_projection_bounded(self):
        trip = base_trip(
            scheduled_arr_epoch=100000.0,
            leg2_dep_epoch=100000.0 + 60 * 60,
            confirmed_pings=[
                {"observed_at_epoch": 0, "delay_min": 0},
                {"observed_at_epoch": 120, "delay_min": 0},
            ],
        )
        result = evaluate_poll(trip, ping(120, 45))
        self.assertEqual(result["delay_velocity"], 0.5)
        self.assertEqual(result["projected_drift_min"], 15.0)


class RoutingTests(unittest.TestCase):
    def test_profiles_choose_accessible_route_and_platform_change_increases_buffer(self):
        graph = station_graph()
        solo = compute_shortest_path(graph, "PF 2", 6)
        lift = compute_shortest_path(graph, "PF2", "PF 6", profile="lift_only")
        luggage = compute_shortest_path(graph, 2, "6", profile="heavy_luggage")
        senior = compute_shortest_path(graph, "2", "PF6", profile="senior")
        multiplied = compute_shortest_path(graph, 2, 6, crowd_mult=2.0, fog_mult=1.5)
        self.assertEqual(solo["shortest_path_ids"], ["PF 2", "PF 6"])
        self.assertTrue(lift["uses_lift"])
        self.assertTrue(luggage["uses_lift"])
        self.assertTrue(senior["uses_lift"])
        same = compute_shortest_path(graph, "PF 2", "PF2")
        unfamiliar = compute_shortest_path(graph, "PF 2", "PF2", familiar=False)
        self.assertEqual(same["base_walk_min"], 0.0)
        self.assertEqual(same["sigma_buf_min"], 1.0)
        self.assertEqual(same["min_walk_min"], 1.0)
        self.assertEqual(unfamiliar["mu_buf_min"], 1.5)
        self.assertGreater(lift["mu_buf_min"], same["mu_buf_min"])
        self.assertEqual(multiplied["base_walk_min"], 2.0)
        self.assertEqual(multiplied["mu_buf_min"], 6.0)
        self.assertEqual(lift["is_illustrative"], True)
        self.assertEqual(lift["layout_note"], "Illustrative station schematic.")

    def test_unmapped_station_and_step_free_fallback(self):
        heuristic = compute_shortest_path(None, 2, 6)
        self.assertTrue(heuristic["is_fallback_heuristic"])
        self.assertFalse(heuristic["elevator_available"])
        graph = {
            "nodes": [{"id": "PF1"}, {"id": "PF3"}],
            "edges": [{"from": "PF1", "to": "PF3", "walk_min": 3, "step_free": False}],
        }
        route = compute_shortest_path(graph, 1, 3, profile="senior")
        self.assertEqual(route["shortest_path_ids"], ["PF1", "PF3"])
        self.assertFalse(route["step_free_route_found"])
        self.assertIn("No step-free route", route["warnings"][0])


class FallbackTests(unittest.TestCase):
    def test_rank_filters_past_departures_and_empty_gap_is_none(self):
        candidates = [
            {"train_no": "past", "dep_epoch": 1000},
            {"train_no": "next", "dep_epoch": 2000},
            {"train_no": "later", "dep_epoch": 2600},
        ]
        ranked = rank_fallbacks(1000, 5, candidates, sigma_eff_min=6)
        self.assertEqual({item["train_no"] for item in ranked}, {"next", "later"})
        self.assertGreaterEqual(ranked[0]["catch_probability"], ranked[1]["catch_probability"])
        expected_gap = (ranked[0]["dep_epoch"] - 1500) / 60
        self.assertAlmostEqual(compute_fallback_gap_min(1500, ranked), expected_gap)
        self.assertIsNone(compute_fallback_gap_min(1000, []))


class PurityTests(unittest.TestCase):
    def test_engine_has_no_nonstandard_or_network_imports(self):
        source = Path(__file__).resolve().parents[1] / "engine.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        blocked = {"boto3", "pandas", "numpy", "requests", "urllib"}
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertFalse(blocked.intersection(imported))


if __name__ == "__main__":
    unittest.main()
