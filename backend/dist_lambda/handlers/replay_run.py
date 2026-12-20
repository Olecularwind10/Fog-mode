"""Run the same replay contract as the local P1 engine."""
import json

try:
    from contracts import PROFILES, SCENARIOS, scenario, stations, trains
    from p1.core.decision_engine import run_replay
    from aws_helpers import json_response
except ImportError:
    from ..contracts import PROFILES, SCENARIOS, scenario, stations, trains
    from ..p1.core.decision_engine import run_replay
    from ..aws_helpers import json_response


def lambda_handler(event, context):
    if event.get("requestContext", {}).get("http", {}).get("method") == "OPTIONS":
        return json_response(200, {})
    try:
        raw = event.get("body") or {}
        body = json.loads(raw) if isinstance(raw, str) else raw
        if not isinstance(body, dict):
            raise ValueError()
    except (TypeError, ValueError):
        return json_response(400, {"error": "Malformed JSON body"})
    scenario_id = body.get("scenario_id")
    trace = scenario(scenario_id) if isinstance(scenario_id, str) else None
    if trace is None:
        return json_response(404, {"error": "Scenario not found", "scenarios": SCENARIOS})
    profile = body.get("profile", "solo")
    sensitivity = body.get("sensitivity", "balanced")
    familiar = body.get("familiar", True)
    if profile not in PROFILES or sensitivity not in ("balanced", "cautious") or not isinstance(familiar, bool):
        return json_response(400, {"error": "Invalid profile, sensitivity or familiarity"})
    override = body.get("platform_override")
    if override is not None and not isinstance(override, dict):
        if not isinstance(override, (str, int)) or isinstance(override, bool) or not str(override).strip():
            return json_response(400, {"error": "Invalid platform override"})
        override = {"to_pf": str(override)}
    if override and any(key not in ("from_pf", "to_pf", "from_position", "to_position") for key in override):
        return json_response(400, {"error": "Invalid platform override fields"})
    if override and any(override.get(key, "middle") not in ("front", "middle", "rear")
                        for key in ("from_position", "to_position")):
        return json_response(400, {"error": "Invalid coach position"})
    result = run_replay(trace, profile=profile, platform_override=override, familiar=familiar,
                        sensitivity=sensitivity, stations_data=stations(), trains_data=trains())
    return json_response(200, result)
