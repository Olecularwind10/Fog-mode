import json

try:
    import engine
    import seed_data
    from aws_helpers import json_response
except ImportError:
    from .. import engine, seed_data
    from ..aws_helpers import json_response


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


def lambda_handler(event, context):
    if event.get("requestContext", {}).get("http", {}).get("method") == "OPTIONS":
        return json_response(200, {})
    body = _body(event)
    if body is None:
        return json_response(400, {"error": "Malformed JSON body"})
    scenario_id = body.get("scenario_id")
    scenario = seed_data.get_scenario(scenario_id)
    if not scenario:
        return json_response(404, {"error": "Scenario not found"})

    profile = body.get("profile", "solo")
    sensitivity = body.get("sensitivity", "balanced")
    familiar = bool(body.get("familiar", True))
    crowd_mult = float(body.get("crowd_mult", 1.0))
    fog_mult = float(body.get("fog_mult", 1.0))
    to_pf = body.get("platform_override")
    if isinstance(to_pf, dict):
        to_pf = to_pf.get("to_pf", scenario["to_pf"])
    to_pf = str(to_pf if to_pf is not None else scenario["to_pf"])

    graph = seed_data.get_station_graph(scenario["transfer_station"])
    walk_route = engine.compute_shortest_path(
        graph,
        scenario["from_pf"], to_pf,
        profile=profile, familiar=familiar,
        crowd_mult=crowd_mult, fog_mult=fog_mult,
    )
    fallbacks = engine.rank_fallbacks(
        scenario["scheduled_arr_epoch"],
        walk_route["mu_buf_min"],
        scenario["fallback_candidates"],
        transfer_profile={"mode": profile, "sensitivity": sensitivity},
        station_graph=graph,
        from_pf=scenario["from_pf"],
        sigma_eff_min=scenario["route_sigma_delay_min"],
    )
    fallback_gap = engine.compute_fallback_gap_min(scenario["leg2_dep_epoch"], fallbacks)
    naive_state = {}
    fog_state = {
        "scheduled_arr_epoch": scenario["scheduled_arr_epoch"],
        "leg2_dep_epoch": scenario["leg2_dep_epoch"],
        "mu_buf_min": walk_route["mu_buf_min"],
        "sigma_buf_min": walk_route["sigma_buf_min"],
        "min_walk_min": walk_route["min_walk_min"],
        "alert_state": "WATCHING",
        "consecutive_deescalations": 0,
        "confirmed_pings": [],
    }
    naive_results = []
    fog_results = []
    for tick in scenario["ticks"]:
        ping = dict(tick)
        if ping.get("feed_status") == "confirmed_arrived":
            ping["confirmed_arrival"] = True
        naive = engine.evaluate_naive(naive_state, ping, buffer_min=10.0)
        fog = engine.evaluate_poll(
            fog_state, ping,
            transfer_profile={"mode": profile, "sensitivity": sensitivity},
            station_buf=walk_route,
            fallback_gap_min=fallback_gap,
            config={"sigma_delay": scenario["route_sigma_delay_min"]},
        )
        naive_state = naive["updated_naive_state"]
        fog_state = fog["updated_trip_state"]
        naive_results.append(naive)
        fog_results.append(fog)
    summary = {
        "naive_alerts": sum(r["decision"] == "SENT" for r in naive_results),
        "fog_mode_alerts": sum(r["decision"] == "SENT" for r in fog_results),
        "fog_mode_suppressed": sum(
            r["decision"] in ("SUPPRESSED_HYSTERESIS", "SUPPRESSED_COOLDOWN")
            for r in fog_results
        ),
    }
    return json_response(200, {
        "scenario_id": scenario_id,
        "title": scenario["title"],
        "description": scenario["description"],
        "summary": summary,
        "walk_route": walk_route,
        "fallbacks": fallbacks,
        "naive_results": naive_results,
        "fog_mode_results": fog_results,
        "scheduled_arr_epoch": scenario["scheduled_arr_epoch"],
        "leg2_dep_epoch": scenario["leg2_dep_epoch"],
    })
