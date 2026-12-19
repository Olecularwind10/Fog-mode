import argparse
import json
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


def resolve_api_url(stack_name, region):
    import boto3
    cfn = boto3.client("cloudformation", region_name=region)
    response = cfn.describe_stacks(StackName=stack_name)
    for output in response["Stacks"][0].get("Outputs", []):
        if output["OutputKey"] == "ApiBaseUrl":
            return output["OutputValue"].rstrip("/")
    raise RuntimeError("ApiBaseUrl output was not found")


def request_json(base_url, method, path, body=None):
    data = None
    headers = {"Content-Type": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    request = Request(base_url + path, data=data, headers=headers, method=method)
    try:
        with urlopen(request, timeout=15) as response:
            status = response.status
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        status = error.code
        try:
            payload = json.loads(error.read().decode("utf-8"))
        except Exception:
            payload = {"error": "HTTP " + str(status)}
    except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError):
        return None, {"error": "request failed"}
    return status, payload


def pass_fail(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}\t{name}" + (f"\t{detail}" if detail else ""))
    return bool(ok)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Smoke test the Fog Mode HTTP API")
    parser.add_argument("--stack-name", default="fog-mode")
    parser.add_argument("--region", default="ap-south-1")
    parser.add_argument("--api-url")
    args = parser.parse_args(argv)

    if args.api_url:
        base_url = args.api_url.rstrip("/")
    else:
        base_url = resolve_api_url(args.stack_name, args.region)

    failures = 0
    status, body = request_json(base_url, "GET", "/stations")
    ok = status == 200 and isinstance(body, dict) and bool(body.get("stations"))
    failures += not pass_fail("GET /stations", ok)

    status, body = request_json(base_url, "GET", "/scenarios")
    ok = status == 200 and isinstance(body, dict) and bool(body.get("scenarios"))
    failures += not pass_fail("GET /scenarios", ok)

    status, body = request_json(base_url, "GET", "/stations/CNB/map?" + urlencode({
        "from_pf": "2", "to_pf": "6", "profile": "lift_only",
    }))
    ok = status == 200 and isinstance(body, dict) and (
        body.get("step_free_route_found") is True or body.get("uses_lift") is True
    )
    failures += not pass_fail("GET CNB lift-only map", ok)

    status, body = request_json(base_url, "GET", "/stations/UNMAPPED/map?" + urlencode({
        "from_pf": "1", "to_pf": "3", "profile": "solo",
    }))
    ok = status == 200 and isinstance(body, dict) and body.get("is_fallback_heuristic") is True
    failures += not pass_fail("GET unmapped station map", ok)

    status, body = request_json(base_url, "GET", "/fallbacks?" + urlencode({"station": "CNB"}))
    ok = status == 200 and isinstance(body, dict) and "fallbacks" in body
    failures += not pass_fail("GET fallbacks", ok)

    status, body = request_json(base_url, "POST", "/replay/run", {
        "scenario_id": "noisy_flapping",
        "profile": "solo",
    })
    ok = False
    if status == 200 and isinstance(body, dict):
        summary = body.get("summary", {})
        ok = summary.get("fog_mode_alerts", 99) < summary.get("naive_alerts", 0) and summary.get("fog_mode_suppressed", 0) >= 1
    failures += not pass_fail("POST noisy replay", ok)

    status, body = request_json(base_url, "POST", "/trips", {
        "leg1_train": "12001",
        "transfer_station": "CNB",
        "leg2_train": "22409",
        "journey_date": "2026-12-20",
        "profile": "solo",
        "mode": "sim",
        "scenario_id": "fog_dropout",
    })
    trip_id = body.get("trip_id") if isinstance(body, dict) else None
    ok = status == 201 and bool(trip_id)
    failures += not pass_fail("POST /trips", ok, trip_id or "")
    if not ok:
        print("trip_id: unavailable")
        print("Lambda: AWS Console > Lambda")
        print("EventBridge Scheduler: AWS Console > Scheduler")
        print("DynamoDB TripEvents: AWS Console > DynamoDB")
        print("SNS: AWS Console > SNS")
        return 1

    sent_alert = False
    for index in range(12):
        tick_body = {}
        if index == 2:
            tick_body["platform_override"] = {"to_pf": "6"}
        status, tick = request_json(base_url, "POST", f"/trips/{trip_id}/tick", tick_body)
        if status == 200 and isinstance(tick, dict) and tick.get("decision") == "SENT":
            sent_alert = True
        if status != 200:
            pass_fail(f"Tick {index + 1}", False, f"HTTP {status}")
            failures += 1
            break
    failures += not pass_fail("Tick loop reached SENT alert", sent_alert)

    status, body = request_json(base_url, "GET", f"/trips/{trip_id}")
    ok = False
    if status == 200 and isinstance(body, dict):
        events = body.get("events", [])
        decisions = {event.get("decision") for event in events}
        ok = "SENT" in decisions and bool(decisions.intersection({
            "SUPPRESSED_HYSTERESIS", "SUPPRESSED_COOLDOWN", "NO_ACTION",
        }))
    failures += not pass_fail("GET created trip with event decisions", ok)

    print(f"trip_id: {trip_id}")
    print("AWS Console demo resources:")
    print("- Lambda: AWS Console > Lambda")
    print("- EventBridge Scheduler: AWS Console > EventBridge > Scheduler")
    print("- DynamoDB TripEvents: AWS Console > DynamoDB > tables")
    print("- SNS: AWS Console > SNS > Topics")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
