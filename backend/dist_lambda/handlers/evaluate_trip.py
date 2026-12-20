import json
from datetime import datetime, timezone

try:
    import engine
    import seed_data
    from contracts import station_route
    from aws_helpers import (
        env, from_dynamo, get_table, json_response, schedule_next_poll,
        cancel_poll_schedule, commit_trip_eval_atomic, to_dynamo, get_sns_client,
    )
    from adapters import railradar, notifier
except ImportError:
    from .. import engine, seed_data
    from ..contracts import station_route
    from ..aws_helpers import (
        env, from_dynamo, get_table, json_response, schedule_next_poll,
        cancel_poll_schedule, commit_trip_eval_atomic, to_dynamo, get_sns_client,
    )
    from ..adapters import railradar, notifier


def _api(event):
    return "requestContext" in event and (
        "http" in event.get("requestContext", {})
        or "pathParameters" in event
    )


def _body(event):
    raw = event.get("body")
    if raw is None:
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def _graph(station_code):
    try:
        table = get_table("STATION_GRAPHS_TABLE")
        item = table.get_item(Key={"station_code": station_code}).get("Item")
        if item:
            return from_dynamo(item)
    except Exception:
        pass
    return seed_data.get_station_graph(station_code)


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method")
    if method == "OPTIONS":
        return json_response(200, {})
    api = _api(event)
    trip_id = event.get("pathParameters", {}).get("trip_id") if api else event.get("trip_id")
    overrides = _body(event) if api else {}
    if not api and event.get("tick_index") is not None:
        overrides["tick_index"] = event["tick_index"]
    if not trip_id:
        return json_response(400, {"error": "trip_id required"}) if api else {"error": "trip_id required"}

    trips_table = get_table("TRIPS_TABLE")
    try:
        raw = trips_table.get_item(Key={"trip_id": trip_id}).get("Item")
    except Exception as error:
        return json_response(500, {"error": "Trip lookup failed"}) if api else {"error": "Trip lookup failed"}
    if not raw:
        return json_response(404, {"error": "Trip not found"}) if api else {"trip_id": trip_id, "error": "Trip not found"}
    trip = from_dynamo(raw)
    station_code = str(trip.get("transfer_station", "")).upper()

    platform_override = overrides.get("platform_override")
    if isinstance(platform_override, dict):
        if platform_override.get("to_pf") is not None:
            trip["to_pf"] = str(platform_override["to_pf"])
    elif platform_override is not None:
        trip["to_pf"] = str(platform_override).strip()
    if overrides.get("profile_override"):
        trip["profile"] = str(overrides["profile_override"])
    if overrides.get("familiar_override") is not None:
        trip["familiar"] = bool(overrides["familiar_override"])

    graph = _graph(station_code)
    walk_route = station_route(station_code, trip.get("from_pf", "2"), trip.get("to_pf", "6"),
                               trip.get("profile", "solo"), bool(trip.get("familiar", True)),
                               trip.get("from_position", "middle"), trip.get("to_position", "middle"))

    mode = str(trip.get("mode", env("TRANSIT_MODE", "sim")))
    old_tick = int(trip.get("sim_tick_index", 0))
    explicit_tick = overrides.get("tick_index")
    new_tick = int(explicit_tick) if explicit_tick is not None else (old_tick + 1 if mode == "sim" else old_tick)
    if mode == "sim":
        new_tick = max(0, new_tick)
    scenario = seed_data.get_scenario(trip.get("scenario_id"))
    if trip.get("simulation_ticks"):
        scenario = {"ticks": trip["simulation_ticks"]}
    ping = railradar.fetch_leg1_ping(
        trip, mode=mode, scenario_data=scenario, tick_index=new_tick,
    )
    ping = dict(ping)
    try:
        advance = max(0.0, float(overrides.get("advance_fog_min", 0.0)))
    except (TypeError, ValueError):
        advance = 0.0
    if advance > 0:
        ping["observed_at_epoch"] = float(ping["observed_at_epoch"]) + advance * 60.0
        ping["feed_status"] = "stale"

    fallbacks = engine.rank_fallbacks(
        trip.get("scheduled_arr_epoch", 0),
        walk_route["mu_buf_min"],
        trip.get("fallbacks", seed_data.find_candidate_fallbacks(
            station_code, trip.get("leg2_dep_epoch", 0), trip.get("journey_date", "2026-12-20"),
        )),
        transfer_profile={"mode": trip.get("profile", "solo"), "sensitivity": trip.get("sensitivity", "balanced")},
        station_graph=graph,
        from_pf=trip.get("from_pf", "2"),
        sigma_eff_min=max(6.0, float(trip.get("sigma_delay", 4.0))),
    )
    fallback_gap = engine.compute_fallback_gap_min(trip.get("leg2_dep_epoch", 0), fallbacks)
    eval_result = engine.evaluate_poll(
        trip, ping,
        transfer_profile={"mode": trip.get("profile", "solo"), "sensitivity": trip.get("sensitivity", "balanced")},
        station_buf=walk_route,
        fallback_gap_min=fallback_gap,
        config={"sigma_delay": trip.get("sigma_delay", 4.0)},
    )
    new_seq = int(trip.get("event_seq", 0)) + 1
    now = datetime.now(timezone.utc)
    iso_utc = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    event_ts = f"{iso_utc}#{new_seq:04d}"
    updated_fields = {
        "to_pf": trip["to_pf"],
        "profile": trip["profile"],
        "familiar": trip["familiar"],
        "walk_route": walk_route,
        "fallbacks": fallbacks,
        "sim_tick_index": new_tick,
        "event_seq": new_seq,
        "scheduled_arr_epoch": trip.get("scheduled_arr_epoch"),
        "leg2_dep_epoch": trip.get("leg2_dep_epoch"),
        **eval_result["updated_trip_state"],
        "p_miss": eval_result["p_miss"],
        "margin_min": eval_result["margin_min"],
        "sigma_eff": eval_result["sigma_eff"],
        "stale_min": eval_result["staleness_min"],
        "feed_stale": eval_result["feed_stale"],
    }
    committed = commit_trip_eval_atomic(
        trips_table, trip_id, int(trip.get("eval_version", 0)), updated_fields,
    )
    if not committed:
        summary = {"trip_id": trip_id, "committed": False, "skipped_duplicate": True}
        return json_response(409, summary) if api else summary

    events_table = get_table("TRIP_EVENTS_TABLE")
    event_item = {
        "trip_id": trip_id,
        "event_ts": event_ts,
        "event_seq": new_seq,
        "delay_min": ping.get("delay_min", 0.0),
        "stale_min": eval_result["staleness_min"],
        "sigma_eff": eval_result["sigma_eff"],
        "p_miss": eval_result["p_miss"],
        "margin_min": eval_result["margin_min"],
        "state": eval_result["alert_state"],
        "alert_type": eval_result["alert_type"],
        "decision": eval_result["decision"],
        "reason": eval_result["reason"],
        "walk_route_pf_pair": f"{trip.get('from_pf', '2')}->{trip.get('to_pf', '6')}",
        "profile": trip["profile"],
        "feed_stale": eval_result["feed_stale"],
        "sim_tick_index": new_tick,
    }
    events_table.put_item(Item=to_dynamo(event_item))

    alert_published = False
    if eval_result["decision"] == "SENT" and eval_result["alert_type"] and env("ALERTS_TOPIC_ARN", ""):
        try:
            sns = get_sns_client()
            notifier.publish_alert(
                env("ALERTS_TOPIC_ARN"), trip, eval_result, fallbacks,
                alert_type=eval_result["alert_type"], sns_client=sns,
            )
            alert_published = True
        except Exception:
            alert_published = False

    next_poll_at = None
    if eval_result["alert_state"] in ("MISSED", "COMPLETED") or eval_result["next_poll_seconds"] is None:
        if env("EVALUATE_LAMBDA_ARN", "") or env("SCHEDULER_ROLE_ARN", ""):
            try:
                cancel_poll_schedule(trip_id)
            except Exception:
                pass
    elif env("EVALUATE_LAMBDA_ARN", "") and env("SCHEDULER_ROLE_ARN", ""):
        try:
            schedule_next_poll(trip_id, eval_result["next_poll_seconds"])
            due = datetime.now(timezone.utc).timestamp() + eval_result["next_poll_seconds"]
            next_poll_at = datetime.fromtimestamp(due, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        except Exception:
            next_poll_at = None

    summary = {
        "trip_id": trip_id,
        "committed": True,
        "skipped_duplicate": False,
        "alert_state": eval_result["alert_state"],
        "prev_state": eval_result["prev_state"],
        "alert_type": eval_result["alert_type"],
        "p_miss": eval_result["p_miss"],
        "margin_min": eval_result["margin_min"],
        "sigma_eff": eval_result["sigma_eff"],
        "feed_stale": eval_result["feed_stale"],
        "decision": eval_result["decision"],
        "reason": eval_result["reason"],
        "walk_route": walk_route,
        "fallbacks": fallbacks,
        "next_poll_at": next_poll_at,
        "sim_tick_index": new_tick,
        "alert_published": alert_published,
    }
    return json_response(200, summary) if api else summary
