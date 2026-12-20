import json
import os
import re
import uuid
from datetime import datetime, timezone

try:
    import engine
    import seed_data
    from contracts import station_route, simulation_ticks
    from aws_helpers import (
        env, from_dynamo, get_sns_client, get_table, json_response,
        schedule_next_poll, to_dynamo,
    )
    from adapters import railradar, notifier
except ImportError:
    from .. import engine, seed_data
    from ..contracts import station_route, simulation_ticks
    from ..aws_helpers import (
        env, from_dynamo, get_sns_client, get_table, json_response,
        schedule_next_poll, to_dynamo,
    )
    from ..adapters import railradar, notifier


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
        return None


def _graph(station_code):
    try:
        table = get_table("STATION_GRAPHS_TABLE")
        item = table.get_item(Key={"station_code": station_code}).get("Item")
        if item:
            return from_dynamo(item)
    except Exception:
        pass
    return seed_data.get_station_graph(station_code)


def _resolve_times(body, station_code):
    if body.get("scheduled_arr_epoch") is not None and body.get("leg2_dep_epoch") is not None:
        sigma = body.get("route_sigma_delay_min", 4.0)
        return float(body["scheduled_arr_epoch"]), float(body["leg2_dep_epoch"]), float(sigma)
    leg1 = str(body["leg1_train"])
    leg2 = str(body["leg2_train"])
    journey_date = body["journey_date"]
    leg1_arrival = None
    leg2_departure = None
    sigma = body.get("route_sigma_delay_min")
    for train in seed_data.TRAINS_SEED:
        if str(train["train_no"]) == leg1:
            for stop in train["stops"]:
                if str(stop["station_code"]).upper() == station_code:
                    leg1_arrival = seed_data.resolve_ist_epoch(journey_date, stop["arr_hhmm"], stop["day_offset"])
                    sigma = sigma if sigma is not None else stop["std_delay_min"]
        if str(train["train_no"]) == leg2:
            for stop in train["stops"]:
                if str(stop["station_code"]).upper() == station_code:
                    leg2_departure = seed_data.resolve_ist_epoch(journey_date, stop["dep_hhmm"], stop["day_offset"])
    if leg1_arrival is None or leg2_departure is None:
        raise ValueError("Trains or transfer station could not be resolved")
    return float(leg1_arrival), float(leg2_departure), float(sigma if sigma is not None else 4.0)


def lambda_handler(event, context):
    if event.get("requestContext", {}).get("http", {}).get("method") == "OPTIONS":
        return json_response(200, {})
    body = _body(event)
    if body is None:
        return json_response(400, {"error": "Malformed JSON body"})
    required = ("leg1_train", "transfer_station", "leg2_train", "journey_date")
    missing = [key for key in required if not body.get(key)]
    if missing:
        return json_response(400, {"error": "Missing required fields", "missing": missing})
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(body["journey_date"])):
        return json_response(400, {"error": "journey_date must use YYYY-MM-DD"})
    profile = body.get("profile", "solo")
    if profile not in ("solo", "heavy_luggage", "senior", "lift_only"):
        return json_response(400, {"error": "Invalid profile"})
    sensitivity = body.get("sensitivity", "balanced")
    if sensitivity not in ("balanced", "cautious"):
        return json_response(400, {"error": "Invalid sensitivity"})
    mode = str(body.get("mode", env("TRANSIT_MODE", "sim")))
    if mode not in ("sim", "live"):
        return json_response(400, {"error": "Invalid mode"})
    station_code = str(body["transfer_station"]).upper()
    try:
        scheduled_arr, leg2_dep, sigma_delay = _resolve_times(body, station_code)
    except (ValueError, KeyError) as error:
        return json_response(400, {"error": str(error)})
    if leg2_dep <= scheduled_arr:
        return json_response(400, {"error": "Leg 2 departs at or before Leg 1 arrival"})

    from_pf = str(body.get("from_pf", "2"))
    to_pf = str(body.get("to_pf", "6"))
    graph = _graph(station_code)
    from_position, to_position = body.get("from_position", "middle"), body.get("to_position", "middle")
    if any(p not in ("front", "middle", "rear") for p in (from_position, to_position)):
        return json_response(400, {"error": "Invalid coach position"})
    walk_route = station_route(station_code, from_pf, to_pf, profile, bool(body.get("familiar", True)),
                               from_position, to_position)
    scenario_id = str(body.get("scenario_id", "dense_fog_dropout"))
    scenario = seed_data.get_scenario(scenario_id)
    ticks = simulation_ticks(scenario_id, scheduled_arr, from_pf) if mode == "sim" else None
    if mode == "sim" and scenario:
        candidates = scenario["fallback_candidates"]
    else:
        candidates = seed_data.find_candidate_fallbacks(
            station_code, leg2_dep, body["journey_date"],
            dest=body.get("dest"),
        )
    fallbacks = engine.rank_fallbacks(
        scheduled_arr, walk_route["mu_buf_min"], candidates,
        transfer_profile={"mode": profile, "sensitivity": sensitivity},
        station_graph=graph, from_pf=from_pf, sigma_eff_min=max(6.0, sigma_delay),
    )
    fallback_gap = engine.compute_fallback_gap_min(leg2_dep, fallbacks)
    ping = railradar.fetch_leg1_ping(
        {"leg1_train": str(body["leg1_train"]), "journey_date": str(body["journey_date"]),
         "scenario_id": scenario_id, "from_pf": from_pf},
        mode=mode, scenario_data={"ticks": ticks} if ticks else scenario, tick_index=0,
    )
    trip_state = {
        "scheduled_arr_epoch": scheduled_arr,
        "leg2_dep_epoch": leg2_dep,
        "mu_buf_min": walk_route["mu_buf_min"],
        "sigma_buf_min": walk_route["sigma_buf_min"],
        "min_walk_min": walk_route["min_walk_min"],
        "sigma_delay": sigma_delay,
        "alert_state": "WATCHING",
        "consecutive_deescalations": 0,
        "last_confirmed_epoch": ping["observed_at_epoch"],
        "confirmed_pings": [],
    }
    eval_result = engine.evaluate_poll(
        trip_state, ping, transfer_profile={"mode": profile, "sensitivity": sensitivity},
        station_buf=walk_route, fallback_gap_min=fallback_gap,
        config={"sigma_delay": sigma_delay},
    )
    trip_id = uuid.uuid4().hex[:12]
    now = datetime.now(timezone.utc)
    iso_utc = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    trip_item = {
        "trip_id": trip_id,
        "leg1_train": str(body["leg1_train"]),
        "leg2_train": str(body["leg2_train"]),
        "transfer_station": station_code,
        "journey_date": str(body["journey_date"]),
        "profile": profile,
        "familiar": bool(body.get("familiar", True)),
        "sensitivity": sensitivity,
        "from_pf": from_pf,
        "to_pf": to_pf,
        "from_position": from_position,
        "to_position": to_position,
        "mode": mode,
        "scenario_id": scenario_id,
        "simulation_ticks": ticks or [],
        "email": body.get("email", ""),
        "telegram_chat_id": body.get("telegram_chat_id", ""),
        "crowd_mult": float(body.get("crowd_mult", 1.0)),
        "fog_mult": float(body.get("fog_mult", 1.0)),
        "scheduled_arr_epoch": scheduled_arr,
        "leg2_dep_epoch": leg2_dep,
        "sigma_delay": sigma_delay,
        "eval_version": 1,
        "sim_tick_index": 0,
        "event_seq": 0,
        "ttl": int(now.timestamp()) + 7 * 86400,
        "walk_route": walk_route,
        "fallbacks": fallbacks,
        **eval_result["updated_trip_state"],
        "p_miss": eval_result["p_miss"],
        "margin_min": eval_result["margin_min"],
        "sigma_eff": eval_result["sigma_eff"],
        "stale_min": eval_result["staleness_min"],
        "feed_stale": eval_result["feed_stale"],
    }
    trips_table = get_table("TRIPS_TABLE")
    events_table = get_table("TRIP_EVENTS_TABLE")
    trips_table.put_item(Item=to_dynamo(trip_item))
    event_item = {
        "trip_id": trip_id,
        "event_ts": f"{iso_utc}#0000",
        "event_seq": 0,
        "delay_min": ping.get("delay_min", 0.0),
        "stale_min": eval_result["staleness_min"],
        "sigma_eff": eval_result["sigma_eff"],
        "p_miss": eval_result["p_miss"],
        "margin_min": eval_result["margin_min"],
        "state": eval_result["alert_state"],
        "alert_type": eval_result["alert_type"],
        "decision": eval_result["decision"],
        "reason": eval_result["reason"],
        "walk_route_pf_pair": f"{from_pf}->{to_pf}",
        "profile": profile,
        "feed_stale": eval_result["feed_stale"],
        "sim_tick_index": 0,
    }
    events_table.put_item(Item=to_dynamo(event_item))

    email_subscription = "skipped"
    email = str(body.get("email", "")).strip()
    topic_arn = env("ALERTS_TOPIC_ARN", "")
    if email and topic_arn:
        try:
            sns = get_sns_client()
            sns.subscribe(TopicArn=topic_arn, Protocol="email", Endpoint=email)
            email_subscription = "pending_confirmation"
        except Exception:
            email_subscription = "error"
    elif email:
        email_subscription = "skipped"

    next_poll_at = None
    if eval_result["next_poll_seconds"] is not None:
        if env("EVALUATE_LAMBDA_ARN", "") and env("SCHEDULER_ROLE_ARN", ""):
            try:
                schedule_next_poll(trip_id, eval_result["next_poll_seconds"])
                due = datetime.now(timezone.utc).timestamp() + eval_result["next_poll_seconds"]
                next_poll_at = datetime.fromtimestamp(due, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
            except Exception:
                next_poll_at = None
    return json_response(201, {
        "trip_id": trip_id,
        "alert_state": eval_result["alert_state"],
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
        "event_count": 1,
        "email_subscription": email_subscription,
    })
