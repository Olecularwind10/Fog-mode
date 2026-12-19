import importlib
import subprocess
import sys
import unittest
from pathlib import Path


BACKEND = Path(__file__).resolve().parents[1]


class ScriptTests(unittest.TestCase):
    def test_seed_dynamo_dry_run(self):
        result = subprocess.run(
            [sys.executable, str(BACKEND / "seed_dynamo.py"), "--dry-run"],
            cwd=str(BACKEND.parent),
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("StationGraphs:", result.stdout)
        self.assertIn("TrainsCache:", result.stdout)

        sys.path.insert(0, str(BACKEND))
        try:
            import seed_dynamo
            graphs, cache = seed_dynamo.build_static_items()
        finally:
            sys.path.pop(0)
        self.assertTrue(graphs)
        self.assertTrue(cache)
        self.assertTrue(all("ttl" not in item for item in cache))

    def test_smoke_test_imports_cleanly(self):
        sys.path.insert(0, str(BACKEND))
        try:
            module = importlib.import_module("smoke_test")
        finally:
            sys.path.pop(0)
        self.assertTrue(callable(module.main))

    def test_template_references_handlers_and_no_secrets(self):
        template = (BACKEND / "template.yaml").read_text(encoding="utf-8")
        for handler in (
            "handlers.register_trip.lambda_handler",
            "handlers.evaluate_trip.lambda_handler",
            "handlers.read_api.lambda_handler",
            "handlers.replay_run.lambda_handler",
            "handlers.telegram_notifier.lambda_handler",
        ):
            self.assertIn(handler, template)
        lower = template.lower()
        forbidden = ("railradar_api_key=", "telegram_bot_token=", "alert_email:", "endpoint: sk-", "endpoint: pk-")
        for marker in forbidden:
            self.assertNotIn(marker, lower)
        self.assertNotRegex(template, r"(AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|bot\d{8,}:)")


if __name__ == "__main__":
    unittest.main()
