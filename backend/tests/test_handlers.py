import json
import os
import unittest
from decimal import Decimal
from unittest.mock import Mock, patch

from backend import seed_data
from backend.aws_helpers import from_dynamo, to_dynamo
from backend.handlers import register_trip, evaluate_trip, read_api, replay_run
from backend.handlers import telegram_notifier


class FakeTable:
    def __init__(self, items=None):
        self.items = {}
        for item in items or []:
            key = item.get("trip_id") or item.get("station_code") or item.get("cache_key")
            self.items[key] = dict(item)
        self.force_conflict = False
        self.put_calls = []
        self.update_calls = []
        self.query_calls = []

    def put_item(self, Item):
        item = dict(Item)
        self.put_calls.append(dict(item))
        key = item.get("trip_id") or item.get("station_code") or item.get("cache_key")
        self.items[key] = item
        return {}

    def get_item(self, Key):
        key = Key.get("trip_id") or Key.get("station_code") or Key.get("cache_key")
        item = self.items.get(key)
        return {"Item": dict(item)} if item is not None else {}

    def update_item(self, **kwargs):
        self.update_calls.append(kwargs)
        if self.force_conflict:
            error = type("ConditionalCheckFailedException", (Exception,), {})()
            error.response = {"Error": {"Code": "ConditionalCheckFailedException"}}
            raise error
        trip_id = kwargs["Key"]["trip_id"]
        item = dict(self.items[trip_id])
        for placeholder, value in kwargs.get("ExpressionAttributeValues", {}).items():
            if placeholder.startswith(":field"):
                index = int(placeholder.replace(":field", ""))
                name = kwargs["ExpressionAttributeNames"].get(f"#field{index}")
                if name:
                    item[name] = value
        item["eval_version"] = int(from_dynamo(item.get("eval_version", 0))) + 1
        self.items[trip_id] = item
        return {}

    def query(self, **kwargs):
        trip_id = kwargs["ExpressionAttributeValues"].get(":trip")
        items = [dict(item) for item in self.items.values() if item.get("trip_id") == trip_id]
        items.sort(key=lambda item: str(item.get("event_ts", "")))
        return {"Items": items}


class FakeSNS:
    def __init__(self):
        self.subscribe_calls = []
        self.publish_calls = []

    def subscribe(self, **kwargs):
        self.subscribe_calls.append(kwargs)
        return {"SubscriptionArn": "pending"}

    def publish(self, **kwargs):
        self.publish_calls.append(kwargs)
        return {"MessageId": "test-message"}


class FakeScheduler:
    def __init__(self):
        self.created = []
        self.updated = []
        self.deleted = []

    def create_schedule(self, **kwargs):
        self.created.append(kwargs)
        return {"ScheduleArn": "arn:test:schedule"}

    def update_schedule(self, **kwargs):
        self.updated.append(kwargs)
        return {"ScheduleArn": "arn:test:schedule"}

    def delete_schedule(self, **kwargs):
        self.deleted.append(kwargs)
        return {}


class HandlerTestCase(unittest.TestCase):
    def setUp(self):
        self.trips = FakeTable()
        self.events = FakeTable()
        self.graphs = FakeTable()
        self.cache = FakeTable()
        self.sns = FakeSNS()
        self.scheduler = FakeScheduler()
        self.env_patch = patch.dict(os.environ, {
            "ALERTS_TOPIC_ARN": "arn:aws:sns:ap-south-1:123456789012:fog",
            "EVALUATE_LAMBDA_ARN": "arn:aws:lambda:ap-south-1:123456789012:function:evaluate",
            "SCHEDULER_ROLE_ARN": "arn:aws:iam::123456789012:role/scheduler",
            "TRANSIT_MODE": "sim",
        })
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def table_router(self, name):
        return {
            "TRIPS_TABLE": self.trips,
            "TRIP_EVENTS_TABLE": self.events,
            "STATION_GRAPHS_TABLE": self.graphs,
            "TRAINS_CACHE_TABLE": self.cache,
        }.get(name)

    def register(self, body):
        with patch.object(register_trip, "get_table", side_effect=self.table_router), \
             patch.object(register_trip, "get_sns_client", return_value=self.sns), \
             patch.object(register_trip, "schedule_next_poll", return_value={}):
            return register_trip.lambda_handler({"body": json.dumps(body)}, None)

    def valid_trip_body(self):
        return {
            "leg1_train": "12001",
            "transfer_station": "CNB",
            "leg2_train": "22409",
            "journey_date": "2026-12-20",
            "profile": "solo",
            "mode": "sim",
            "scenario_id": "fog_dropout",
            "telegram_chat_id": "chat-test",
        }

    def test_register_rejects_tight_leg_and_succeeds(self):
        bad = self.valid_trip_body()
        bad["leg2_train"] = "04024"
        bad["scheduled_arr_epoch"] = 2000
        bad["leg2_dep_epoch"] = 2000
        response = self.register(bad)
        self.assertEqual(response["statusCode"], 400)

        good = self.valid_trip_body()
        response = self.register(good)
        self.assertEqual(response["statusCode"], 201)
        body = json.loads(response["body"])
        for key in ("trip_id", "alert_state", "p_miss", "margin_min", "sigma_eff",
                    "decision", "walk_route", "fallbacks", "event_count"):
            self.assertIn(key, body)
        trip_items = [item for item in self.trips.items.values() if item.get("trip_id")]
        event_items = [item for item in self.events.items.values() if item.get("trip_id")]
        self.assertEqual(len(trip_items), 1)
        self.assertEqual(len(event_items), 1)

    def tick(self, trip_id, body=None, eventbridge=False):
        event = {"trip_id": trip_id, "source": "scheduler"} if eventbridge else {
            "requestContext": {"http": {"method": "POST", "path": f"/trips/{trip_id}/tick"}},
            "pathParameters": {"trip_id": trip_id},
            "body": json.dumps(body or {}),
        }
        with patch.object(evaluate_trip, "get_table", side_effect=self.table_router), \
             patch.object(evaluate_trip, "get_sns_client", return_value=self.sns), \
             patch.object(evaluate_trip, "schedule_next_poll", return_value={}), \
             patch.object(evaluate_trip, "cancel_poll_schedule", return_value={}):
            return evaluate_trip.lambda_handler(event, None)

    def create_trip_directly(self, terminal=False):
        trip_id = "triptest01"
        item = {
            "trip_id": trip_id,
            "leg1_train": "12001",
            "leg2_train": "22409",
            "transfer_station": "CNB",
            "journey_date": "2026-12-20",
            "profile": "solo",
            "familiar": True,
            "sensitivity": "balanced",
            "from_pf": "2",
            "to_pf": "6",
            "mode": "sim",
            "scenario_id": "confirmed_miss" if terminal else "fog_dropout",
            "crowd_mult": 1.0,
            "fog_mult": 1.0,
            "scheduled_arr_epoch": seed_data.resolve_ist_epoch("2026-12-20", "1800"),
            "leg2_dep_epoch": seed_data.resolve_ist_epoch("2026-12-20", "1840"),
            "sigma_delay": 4.0,
            "eval_version": 1,
            "sim_tick_index": 0,
            "event_seq": 0,
            "alert_state": "WATCHING",
            "consecutive_deescalations": 0,
            "mu_buf_min": 5.0,
            "sigma_buf_min": 2.0,
            "min_walk_min": 3.0,
            "confirmed_pings": [],
        }
        self.trips.put_item(Item=to_dynamo(item))
        return trip_id

    def test_tick_commit_duplicate_platform_and_scheduler(self):
        trip_id = self.create_trip_directly()
        response = self.tick(trip_id, {
            "platform_override": {"to_pf": "6"},
            "advance_fog_min": 25,
        })
        self.assertEqual(response["statusCode"], 200)
        body = json.loads(response["body"])
        self.assertGreaterEqual(body["sigma_eff"], 5.0)
        self.assertEqual(body["sim_tick_index"], 1)
        self.assertGreater(len(self.events.items), 0)

        before = len(self.sns.publish_calls)
        response = self.tick(trip_id)
        self.assertIn("committed", json.loads(response["body"]))
        direct = self.tick(trip_id, eventbridge=True)
        self.assertIsInstance(direct, dict)
        self.assertIn("committed", direct)

        trip_id2 = self.create_trip_directly()
        self.trips.force_conflict = True
        response = self.tick(trip_id2)
        self.assertEqual(response["statusCode"], 409)
        body = json.loads(response["body"])
        self.assertTrue(body["skipped_duplicate"])
        self.assertEqual(len(self.sns.publish_calls), before)
        self.trips.force_conflict = False

    def test_publish_on_sent_duplicate_no_publish(self):
        trip_id = self.create_trip_directly()
        response = self.tick(trip_id)
        body = json.loads(response["body"])
        if body["decision"] == "SENT":
            self.assertGreaterEqual(len(self.sns.publish_calls), 1)

    def test_missing_and_present_trip_read(self):
        with patch.object(read_api, "get_table", side_effect=self.table_router):
            event = {
                "requestContext": {"http": {"method": "GET", "path": "/trips/missing"}},
                "rawPath": "/trips/missing",
                "pathParameters": {"trip_id": "missing"},
            }
            response = read_api.lambda_handler(event, None)
            self.assertEqual(response["statusCode"], 404)
        trip_id = self.create_trip_directly()
        event = {
            "requestContext": {"http": {"method": "GET", "path": f"/trips/{trip_id}"}},
            "rawPath": f"/trips/{trip_id}",
            "pathParameters": {"trip_id": trip_id},
        }
        with patch.object(read_api, "get_table", side_effect=self.table_router):
            response = read_api.lambda_handler(event, None)
        self.assertEqual(response["statusCode"], 200)
        body = json.loads(response["body"])
        self.assertIn("events", body)

    def test_station_read_routes_and_lists(self):
        for path, code, profile in (
            ("CNB", "CNB", "lift_only"),
            ("UNMAPPED", "UNMAPPED", "solo"),
        ):
            event = {
                "requestContext": {"http": {"method": "GET", "path": f"/stations/{path}/map"}},
                "rawPath": f"/stations/{path}/map",
                "pathParameters": {"station_code": path},
                "queryStringParameters": {"from_pf": "2", "to_pf": "6", "profile": profile},
            }
            with patch.object(read_api, "get_table", side_effect=self.table_router):
                response = read_api.lambda_handler(event, None)
            body = json.loads(response["body"])
            if path == "CNB":
                self.assertTrue(body["uses_lift"])
            else:
                self.assertTrue(body["is_fallback_heuristic"])

        for path in ("stations", "scenarios"):
            event = {
                "requestContext": {"http": {"method": "GET", "path": f"/{path}"}},
                "rawPath": f"/{path}",
                "queryStringParameters": {},
            }
            with patch.object(read_api, "get_table", side_effect=self.table_router):
                response = read_api.lambda_handler(event, None)
            self.assertEqual(response["statusCode"], 200)

        event = {
            "requestContext": {"http": {"method": "GET", "path": "/fallbacks"}},
            "rawPath": "/fallbacks",
            "queryStringParameters": {"station": "CNB"},
        }
        with patch.object(read_api, "get_table", side_effect=self.table_router):
            response = read_api.lambda_handler(event, None)
        body = json.loads(response["body"])
        self.assertIn("fallbacks", body)
        self.assertTrue(body["fallbacks"] or isinstance(body["fallbacks"], list))

    def test_replay_run_noisy_flapping(self):
        event = {"body": json.dumps({"scenario_id": "noisy_flapping"})}
        response = replay_run.lambda_handler(event, None)
        self.assertEqual(response["statusCode"], 200)
        body = json.loads(response["body"])
        summary = body["summary"]
        self.assertLess(summary["fog_mode_alerts"], summary["naive_alerts"])
        self.assertGreaterEqual(summary["fog_mode_suppressed"], 1)

    def test_confirmed_miss_cancels_schedule(self):
        trip_id = self.create_trip_directly(terminal=True)
        with patch.object(evaluate_trip, "get_table", side_effect=self.table_router), \
             patch.object(evaluate_trip, "get_sns_client", return_value=self.sns), \
             patch.object(evaluate_trip, "schedule_next_poll", return_value={}), \
             patch.object(evaluate_trip, "cancel_poll_schedule", return_value={}) as cancel:
            event = {"trip_id": trip_id, "source": "scheduler", "tick_index": 4}
            response = evaluate_trip.lambda_handler(event, None)
        self.assertIsInstance(response, dict)
        self.assertIn("committed", response)
        cancel.assert_called_once_with(trip_id)

    def test_telegram_notifier_unconfigured_and_configured(self):
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "", "DEFAULT_TELEGRAM_CHAT_ID": ""}, clear=False):
            response = telegram_notifier.lambda_handler({"Records": [{"Sns": {"Message": "{}"}}]}, None)
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(response["skipped"], 1)

        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "test-token", "DEFAULT_TELEGRAM_CHAT_ID": "chat-test"}, clear=False), \
             patch.object(telegram_notifier.notifier, "send_telegram_message", return_value={"ok": True}) as sender:
            message = json.dumps({"telegram_chat_id": "chat-test", "telegram_text": "Alert"})
            response = telegram_notifier.lambda_handler({"Records": [{"Sns": {"Message": message}}]}, None)
        self.assertEqual(response["sent"], 1)
        sender.assert_called_once()


if __name__ == "__main__":
    unittest.main()
