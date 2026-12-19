import json
from decimal import Decimal
import re
import unittest
from unittest.mock import Mock, patch

from backend import seed_data
from backend.aws_helpers import (
    commit_trip_eval_atomic,
    from_dynamo,
    schedule_next_poll,
    to_dynamo,
)
from backend.engine import evaluate_naive, evaluate_poll, rank_fallbacks
from backend.adapters.railradar import fetch_leg1_ping
from backend.adapters.notifier import publish_alert, render_alert


class DynamoAndSchedulerTests(unittest.TestCase):
    def test_dynamo_round_trip_nested_values(self):
        source = {
            "bool": True,
            "false": False,
            "int": 7,
            "float": 1.25,
            "none": None,
            "nested": {"items": [1, 2.5, False]},
        }
        converted = to_dynamo(source)
        self.assertIs(converted["bool"], True)
        self.assertIsInstance(converted["int"], int)
        self.assertIsInstance(converted["float"], Decimal)
        self.assertEqual(from_dynamo(converted), source)

    def test_schedule_formats_at_and_updates_on_conflict(self):
        conflict = type("ConflictException", (Exception,), {})()
        conflict.response = {"Error": {"Code": "ConflictException"}}
        scheduler = Mock()
        scheduler.create_schedule.side_effect = conflict
        result = schedule_next_poll(
            "trip/with bad chars",
            300,
            scheduler_client=scheduler,
            target_arn="arn:aws:lambda:ap-south-1:123456789012:function:evaluate",
            role_arn="arn:aws:iam::123456789012:role/scheduler",
        )
        create_request = scheduler.create_schedule.call_args.kwargs
        expression = create_request["ScheduleExpression"]
        self.assertTrue(expression.startswith("at("))
        self.assertTrue(expression.endswith(")"))
        self.assertNotIn("Z", expression)
        self.assertRegex(expression, r"^at\(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\)$")
        self.assertEqual(create_request["ScheduleExpressionTimezone"], "UTC")
        self.assertEqual(create_request["ActionAfterCompletion"], "DELETE")
        self.assertEqual(create_request["FlexibleTimeWindow"], {"Mode": "OFF"})
        scheduler.update_schedule.assert_called_once()
        self.assertIsNotNone(result)

    def test_atomic_commit_success_and_conflict(self):
        table = Mock()
        table.update_item.return_value = {}
        self.assertTrue(commit_trip_eval_atomic(table, "trip-1", 0, {"alert_state": "WATCHING"}))
        request = table.update_item.call_args.kwargs
        self.assertIn("attribute_not_exists(eval_version)", request["ConditionExpression"])

        conflict = type("ConditionalCheckFailedException", (Exception,), {})()
        conflict.response = {"Error": {"Code": "ConditionalCheckFailedException"}}
        table.update_item.side_effect = conflict
        self.assertFalse(commit_trip_eval_atomic(table, "trip-1", 3, {"p_miss": 0.4}))
        request = table.update_item.call_args.kwargs
        self.assertEqual(request["ConditionExpression"], "eval_version = :expected")


class RailRadarTests(unittest.TestCase):
    def test_live_cache_hit_skips_http(self):
        table = Mock()
        table.get_item.return_value = {"Item": {
            "cache_key": "LIVE#12001#2026-12-20",
            "observed_at_epoch": 1000,
            "last_confirmed_epoch": 900,
            "delay_min": 7,
            "platform": "2",
            "feed_status": "live",
            "actual_arr_epoch": None,
        }}
        with patch("backend.adapters.railradar.urlopen") as urlopen:
            ping = fetch_leg1_ping(
                {"leg1_train": "12001", "journey_date": "2026-12-20"},
                trains_cache_table=table,
                mode="live",
            )
        urlopen.assert_not_called()
        self.assertEqual(ping["last_confirmed_epoch"], 900)
        self.assertEqual(ping["source"], "live_cache")

    def test_http_429_uses_cached_stale_ping(self):
        cached = {
            "cache_key": "LIVE#12001#2026-12-20",
            "observed_at_epoch": 1000,
            "last_confirmed_epoch": 900,
            "delay_min": 7,
            "platform": "2",
            "feed_status": "stale",
            "actual_arr_epoch": None,
        }
        table = Mock()
        table.get_item.side_effect = [{"Item": cached}, {"Item": cached}]
        error = type("HTTP429", (Exception,), {})()
        from urllib.error import HTTPError
        http_error = HTTPError("https://api.railradar.in/429", 429, "Too Many Requests", {}, None)
        with patch("backend.adapters.railradar.urlopen", side_effect=http_error):
            ping = fetch_leg1_ping(
                {"leg1_train": "12001", "journey_date": "2026-12-20"},
                trains_cache_table=table,
                mode="live",
                now_epoch=2000,
            )
        self.assertEqual(ping["last_confirmed_epoch"], 900)
        self.assertEqual(ping["feed_status"], "stale")


class NotifierTests(unittest.TestCase):
    def test_all_templates_render_required_keys(self):
        trip = {"trip_id": "trip-1", "leg1_train": "12001", "leg2_train": "22409", "transfer_station": "CNB", "to_pf": "6"}
        result = {"p_miss": 0.42, "margin_min": -2.0, "sigma_eff": 7.0, "staleness_min": 22.0}
        for alert_type in ("AT_RISK", "CRITICAL", "FEED_STALE", "RECOVERED", "MISSED"):
            rendered = render_alert(alert_type, trip, result, [{"train_no": "12192", "train_name": "Fallback", "dep_epoch": 1234}])
            self.assertTrue(rendered["subject"])
            self.assertIn("P_miss", rendered["body"])
            self.assertIn("Doubt", rendered["body"])
            self.assertIn("Fallback", rendered["telegram_text"])

    def test_publish_alert_uses_json_message_structure(self):
        sns = Mock()
        sns.publish.return_value = {"MessageId": "msg-1"}
        trip = {"trip_id": "trip-1", "telegram_chat_id": "chat-1", "transfer_station": "CNB"}
        result = {"p_miss": 0.7, "margin_min": -1, "sigma_eff": 6, "staleness_min": 5, "alert_type": "CRITICAL"}
        publish_alert("arn:test", trip, result, [], "CRITICAL", sns_client=sns)
        request = sns.publish.call_args.kwargs
        self.assertEqual(request["MessageStructure"], "json")
        message = json.loads(request["Message"])
        self.assertIn("default", message)
        self.assertIn("lambda", message)
        lambda_payload = json.loads(message["lambda"])
        self.assertEqual(lambda_payload["alert_type"], "CRITICAL")
        self.assertEqual(lambda_payload["trip_id"], "trip-1")


class ScenarioFixtureTests(unittest.TestCase):
    def _run_scenario(self, scenario_id, profile="solo"):
        scenario = seed_data.get_scenario(scenario_id)
        trip = {
            "scheduled_arr_epoch": scenario["scheduled_arr_epoch"],
            "leg2_dep_epoch": scenario["leg2_dep_epoch"],
            "mu_buf_min": 5.0,
            "sigma_buf_min": 2.0,
            "min_walk_min": 3.0,
            "alert_state": "WATCHING",
            "consecutive_deescalations": 0,
            "last_confirmed_epoch": scenario["ticks"][0]["observed_at_epoch"],
            "confirmed_pings": [],
        }
        fog_state = dict(trip)
        naive_state = dict(trip)
        fog_results = []
        naive_results = []
        for tick in scenario["ticks"]:
            ping = dict(tick)
            if ping.get("feed_status") == "confirmed_arrived":
                ping["confirmed_arrival"] = True
            fog = evaluate_poll(
                fog_state,
                ping,
                transfer_profile=profile,
                station_buf={"mu_buf_min": 5.0, "sigma_buf_min": 2.0, "min_walk_min": 3.0},
                fallback_gap_min=seed_data.find_candidate_fallbacks(scenario["transfer_station"], scenario["leg2_dep_epoch"], "2026-12-20") and 60,
                config={"sigma_delay": scenario["route_sigma_delay_min"]},
            )
            naive = evaluate_naive(naive_state, ping)
            fog_state = fog["updated_trip_state"]
            naive_state = naive["updated_naive_state"]
            fog_results.append(fog)
            naive_results.append(naive)
        return scenario, fog_results, naive_results

    def test_four_seed_scenarios(self):
        fog_dropout, fog, _ = self._run_scenario("fog_dropout")
        sigma_values = [item["sigma_eff"] for item in fog]
        stale_indices = [i for i, item in enumerate(fog) if item["alert_type"] == "FEED_STALE"]
        self.assertGreater(max(sigma_values), sigma_values[0])
        self.assertEqual(len(stale_indices), 1)

        _, fog, naive = self._run_scenario("noisy_flapping")
        fog_sent = sum(item["decision"] == "SENT" for item in fog)
        naive_sent = sum(item["alert_fired"] for item in naive)
        suppressed = sum(item["decision"] in ("SUPPRESSED_HYSTERESIS", "SUPPRESSED_COOLDOWN") for item in fog)
        self.assertLess(fog_sent, naive_sent)
        self.assertGreater(suppressed, 0)

        _, fog, _ = self._run_scenario("false_alarm_recovery")
        recovered = [item for item in fog if item["alert_type"] == "RECOVERED"]
        self.assertEqual(len(recovered), 1)

        scenario, fog, _ = self._run_scenario("confirmed_miss")
        ranked = rank_fallbacks(
            scenario["scheduled_arr_epoch"],
            5.0,
            scenario["fallback_candidates"],
            top_k=3,
        )
        self.assertTrue(ranked)
        self.assertEqual(fog[-1]["alert_state"], "MISSED")
        self.assertIsNone(fog[-1]["next_poll_seconds"])


class SeedDataTests(unittest.TestCase):
    def test_seed_shapes_and_profiles(self):
        for code in ("CNB", "NDLS", "AGC"):
            graph = seed_data.get_station_graph(code)
            self.assertTrue(graph["is_illustrative"])
            ids = {node["id"] for node in graph["nodes"]}
            self.assertTrue({"PF2", "PF3", "PF6", "LIFT"}.issubset(ids))
            self.assertTrue(any(edge["step_free"] is False for edge in graph["edges"]))
            self.assertTrue(any(edge["step_free"] is True for edge in graph["edges"]))
        self.assertEqual(len(seed_data.PRESETS), 4)
        self.assertEqual(set(seed_data.SCENARIOS), {"fog_dropout", "noisy_flapping", "false_alarm_recovery", "confirmed_miss"})


if __name__ == "__main__":
    unittest.main()
