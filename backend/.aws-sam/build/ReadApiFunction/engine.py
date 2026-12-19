"""Pure-Python station routing and uncertainty-aware transfer decisions."""

import heapq
import math
import re
from typing import Any, Optional


_PROFILES = {
    "solo": (False, 1.0),
    "heavy_luggage": (True, 1.20),
    "senior": (True, 1.35),
    "lift_only": (True, 1.25),
}
_TERMINAL_STATES = ("MISSED", "COMPLETED")


def _platform_key(value: Any) -> str:
    text = str(value).strip().upper()
    text = re.sub(r"^PF\s*", "", text)
    text = re.sub(r"\s+", "", text)
    return text


def _number(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(result) or math.isinf(result):
        return default
    return result


def _graph_parts(graph_dict: Optional[dict]) -> tuple:
    if not isinstance(graph_dict, dict):
        return [], [], "", False
    raw_nodes = graph_dict.get("nodes", [])
    if isinstance(raw_nodes, dict):
        nodes = []
        for node_id, node in raw_nodes.items():
            item = dict(node) if isinstance(node, dict) else {"label": str(node)}
            item.setdefault("id", node_id)
            nodes.append(item)
    elif isinstance(raw_nodes, list):
        nodes = [dict(node) for node in raw_nodes if isinstance(node, dict)]
    else:
        nodes = []
    raw_edges = graph_dict.get("edges", [])
    edges = [dict(edge) for edge in raw_edges if isinstance(edge, dict)] if isinstance(raw_edges, list) else []
    station_code = str(graph_dict.get("station_code", graph_dict.get("code", "")))
    return nodes, edges, station_code, graph_dict.get("directed") is True


def _node_identity(node: dict) -> str:
    for key in ("id", "platform", "label", "name"):
        if node.get(key) is not None:
            return str(node[key])
    return ""


def _find_platform(nodes: list, platform: Any) -> Optional[str]:
    wanted = _platform_key(platform)
    if not wanted:
        return None
    for node in nodes:
        identity = _node_identity(node)
        candidates = [identity]
        for key in ("platform", "label", "name"):
            if node.get(key) is not None:
                candidates.append(str(node[key]))
        if any(_platform_key(candidate) == wanted for candidate in candidates):
            return identity
    return None


def _dijkstra(nodes: list, edges: list, start: str, goal: str, directed: bool,
              step_free_only: bool) -> Optional[tuple]:
    adjacency = {}
    for edge_index, edge in enumerate(edges):
        source = str(edge.get("from", edge.get("source", edge.get("u", ""))))
        target = str(edge.get("to", edge.get("target", edge.get("v", ""))))
        if not source or not target:
            continue
        if step_free_only and not bool(edge.get("step_free", False)):
            continue
        walk = max(0.0, _number(edge.get("walk_min", edge.get("weight", 0.0))))
        edge_crowd = max(0.0, _number(edge.get("crowd_factor", 1.0), 1.0))
        cost = walk * edge_crowd
        adjacency.setdefault(source, []).append((target, cost, edge_index))
        if not directed:
            adjacency.setdefault(target, []).append((source, cost, edge_index))

    distances = {start: 0.0}
    previous = {}
    queue = [(0.0, start)]
    while queue:
        distance, node = heapq.heappop(queue)
        if distance != distances.get(node):
            continue
        if node == goal:
            break
        for neighbor, cost, edge_index in adjacency.get(node, []):
            candidate = distance + cost
            if candidate < distances.get(neighbor, float("inf")):
                distances[neighbor] = candidate
                previous[neighbor] = (node, edge_index)
                heapq.heappush(queue, (candidate, neighbor))
    if goal not in distances:
        return None
    path_nodes = [goal]
    path_edge_indices = []
    cursor = goal
    while cursor != start:
        cursor, edge_index = previous[cursor]
        path_nodes.append(cursor)
        path_edge_indices.append(edge_index)
    path_nodes.reverse()
    path_edge_indices.reverse()
    return distances[goal], path_nodes, path_edge_indices


def _fallback_route(graph_dict: Optional[dict], from_pf: Any, to_pf: Any,
                    profile: str, familiar: bool, crowd_mult: float,
                    fog_mult: float) -> dict:
    start = _platform_key(from_pf)
    end = _platform_key(to_pf)
    try:
        difference = abs(int(start) - int(end))
    except (TypeError, ValueError):
        difference = 99
    heuristic = 2.0 if difference == 0 else (5.5 if difference <= 2 else 9.5)
    pace = _PROFILES.get(profile, _PROFILES["solo"])[1]
    base_walk = heuristic
    wayfinding = 0.0 if familiar else 1.5
    mu = base_walk * pace * max(0.0, crowd_mult) * max(0.0, fog_mult) + wayfinding
    sigma = max(1.0, mu * 0.25)
    station_code = graph_dict.get("station_code", graph_dict.get("code", "")) if isinstance(graph_dict, dict) else ""
    warning = "Station layout is unmapped; using an illustrative transfer heuristic."
    return {
        "station_code": str(station_code),
        "from_pf": from_pf,
        "to_pf": to_pf,
        "profile": profile,
        "nodes": [],
        "edges": [],
        "shortest_path_ids": [],
        "shortest_path_edges": [],
        "base_walk_min": base_walk,
        "mu_buf_min": mu,
        "sigma_buf_min": sigma,
        "min_walk_min": max(1.0, mu - sigma),
        "elevator_available": False,
        "uses_lift": False,
        "step_free_route_found": False,
        "direction_hint": "Use the station's posted signs to reach the destination platform.",
        "is_fallback_heuristic": True,
        "warnings": [warning],
    }


def compute_shortest_path(graph_dict, from_pf, to_pf, profile="solo", familiar=True,
                          crowd_mult=1.0, fog_mult=1.0) -> dict:
    """Return a profile-aware shortest transfer route and its uncertainty buffer."""
    profile = profile if profile in _PROFILES else "solo"
    nodes, edges, station_code, directed = _graph_parts(graph_dict)
    start = _find_platform(nodes, from_pf)
    goal = _find_platform(nodes, to_pf)
    if not nodes or start is None or goal is None:
        return _fallback_route(graph_dict, from_pf, to_pf, profile, familiar, crowd_mult, fog_mult)

    all_nodes = { _node_identity(node): node for node in nodes if _node_identity(node) }
    warnings = []
    elevator_available = any(
        str(node.get("type", "")).lower() in ("lift", "elevator")
        or bool(node.get("elevator_available", False))
        for node in nodes
    ) or any(
        str(edge.get("type", edge.get("kind", ""))).lower() in ("lift", "elevator")
        for edge in edges
    )

    same_platform = start == goal
    route = (0.0, [start], []) if same_platform else None
    accessible_profile, pace = _PROFILES[profile]
    step_free_route = route
    if not same_platform:
        step_free_route = _dijkstra(nodes, edges, start, goal, directed, True)
        route = _dijkstra(
            nodes, edges, start, goal, directed, accessible_profile,
        )
        if route is None and accessible_profile:
            warnings.append("No step-free route exists; using the shortest unconstrained route.")
            route = _dijkstra(
                nodes, edges, start, goal, directed, False,
            )
    if route is None:
        warnings.append("No connecting route was found in the station graph.")
        return _fallback_route(graph_dict, from_pf, to_pf, profile, familiar, crowd_mult, fog_mult)

    route_cost, path_ids, edge_indices = route
    selected_edges = [edges[index] for index in edge_indices]
    uses_lift = any(
        str(edge.get("type", edge.get("kind", ""))).lower() in ("lift", "elevator")
        or bool(edge.get("uses_lift", False))
        for edge in selected_edges
    )
    if same_platform:
        base_walk, sigma, minimum = 0.0, 1.0, 1.0
        mu = 0.0 if familiar else 1.5
    else:
        base_walk = route_cost
        route_scale = (
            pace * max(0.0, _number(crowd_mult, 1.0))
            * max(0.0, _number(fog_mult, 1.0))
        )
        edge_sigma = sum(max(0.0, _number(edge.get("sigma_buf_min", 0.0))) for edge in selected_edges)
        sigma = max(1.0, edge_sigma * route_scale if edge_sigma else base_walk * route_scale * 0.20)
        mu = base_walk * route_scale + (0.0 if familiar else 1.5)
        minimum = max(1.0, mu - sigma)

    path_step_free = all(bool(edge.get("step_free", False)) for edge in selected_edges)
    step_free_found = step_free_route is not None
    if profile != "solo" and not path_step_free and step_free_route is None:
        step_free_found = False
    destination = all_nodes.get(goal, {})
    direction_hint = str(destination.get("direction_hint", destination.get("hint", "")))
    if not direction_hint:
        direction_hint = "Follow station signs to " + str(to_pf) + "."

    result = {
        "station_code": station_code,
        "from_pf": from_pf,
        "to_pf": to_pf,
        "profile": profile,
        "nodes": nodes,
        "edges": edges,
        "shortest_path_ids": path_ids,
        "shortest_path_edges": selected_edges,
        "base_walk_min": base_walk,
        "mu_buf_min": mu,
        "sigma_buf_min": sigma,
        "min_walk_min": minimum,
        "elevator_available": elevator_available,
        "uses_lift": uses_lift,
        "step_free_route_found": step_free_found,
        "direction_hint": direction_hint,
        "is_fallback_heuristic": False,
        "warnings": warnings,
    }
    if "is_illustrative" in graph_dict:
        result["is_illustrative"] = graph_dict["is_illustrative"]
    if "layout_note" in graph_dict:
        result["layout_note"] = graph_dict["layout_note"]
    return result


def normal_cdf(z):
    """Standard normal cumulative distribution function."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _get_epoch(mapping: dict, *keys: str, default: Optional[float] = None) -> Optional[float]:
    for key in keys:
        if mapping.get(key) is not None:
            return _number(mapping[key], default if default is not None else 0.0)
    return default


def _pings_for_velocity(trip_state: dict, ping: dict) -> list:
    prior = trip_state.get("confirmed_pings", trip_state.get("ping_history", []))
    pings = [dict(item) for item in prior[-2:] if isinstance(item, dict)] if isinstance(prior, list) else []
    observed_at = _get_epoch(ping, "observed_at_epoch", "timestamp_epoch")
    confirmed_at = _get_epoch(ping, "last_confirmed_epoch")
    is_fresh_confirmation = confirmed_at is None or observed_at is None or confirmed_at >= observed_at
    if ping.get("confirmed", True) and is_fresh_confirmation:
        pings.append(dict(ping))
    return pings[-3:]


def _velocity(pings: list) -> float:
    if len(pings) < 2:
        return 0.0
    first = pings[0]
    last = pings[-1]
    first_time = _get_epoch(first, "observed_at_epoch", "timestamp_epoch")
    last_time = _get_epoch(last, "observed_at_epoch", "timestamp_epoch")
    elapsed = (last_time - first_time) / 60.0 if first_time is not None and last_time is not None else 0.0
    if elapsed <= 0:
        return 0.0
    first_delay = _number(first.get("delay_min", 0.0))
    last_delay = _number(last.get("delay_min", 0.0))
    return max(-0.5, min(0.5, (last_delay - first_delay) / elapsed))


def _threshold(transfer_profile: Any, fallback_gap_min: Optional[float]) -> float:
    profile = transfer_profile
    if isinstance(profile, dict):
        profile = profile.get("sensitivity", profile.get("mode", profile.get("profile", "")))
    threshold = 0.35
    if str(profile).lower() == "cautious":
        threshold -= 0.05
    if fallback_gap_min is None or fallback_gap_min >= 120:
        threshold -= 0.08
    elif fallback_gap_min <= 15:
        threshold += 0.08
    return max(0.20, min(0.50, threshold))


def evaluate_poll(trip_state, ping, transfer_profile=None, station_buf=None,
                  fallback_gap_min=None, config=None) -> dict:
    """Evaluate one observation without mutating either supplied mapping."""
    state = dict(trip_state or {})
    observation = dict(ping or {})
    settings = dict(config or {})
    previous = str(state.get("alert_state", state.get("state", "WATCHING")))
    if previous not in ("WATCHING", "AT_RISK", "CRITICAL", "MISSED", "COMPLETED"):
        previous = "WATCHING"
    now_epoch = _get_epoch(observation, "observed_at_epoch", "timestamp_epoch", default=0.0)
    last_confirmed = _get_epoch(
        observation, "last_confirmed_epoch",
        default=_get_epoch(state, "last_confirmed_epoch", default=now_epoch),
    )
    staleness = max(0.0, (now_epoch - last_confirmed) / 60.0)
    buffer_values = dict(station_buf or {})
    if not buffer_values and isinstance(state.get("station_buf"), dict):
        buffer_values = dict(state["station_buf"])
    mu = _number(buffer_values.get("mu_buf_min", state.get("mu_buf_min", 0.0)))
    sigma_buf = max(0.0, _number(buffer_values.get("sigma_buf_min", state.get("sigma_buf_min", 0.0))))
    min_walk = max(0.0, _number(buffer_values.get("min_walk_min", state.get("min_walk_min", mu))))

    delay_sigma = max(0.0, _number(settings.get("sigma_delay", state.get("sigma_delay", 4.0)), 4.0))
    sigma_eff = max(0.5, math.sqrt(delay_sigma ** 2 + sigma_buf ** 2 + (1.1 * math.sqrt(staleness)) ** 2))
    pings = _pings_for_velocity(state, observation)
    velocity = _velocity(pings)
    scheduled_arrival = _get_epoch(
        state, "scheduled_arr_epoch", "base_arr_epoch", "expected_arr_epoch",
        default=_get_epoch(observation, "scheduled_arr_epoch", "expected_arr_epoch", default=0.0),
    )
    delay = _number(observation.get("delay_min", 0.0))
    observed_eta = _get_epoch(observation, "expected_arr_epoch")
    base_expected_arrival = observed_eta if observed_eta is not None else scheduled_arrival + delay * 60.0
    explicit_time_to_arrival = state.get("time_to_arr_min", settings.get("time_to_arr_min"))
    if explicit_time_to_arrival is None:
        time_to_arrival = max(0.0, (base_expected_arrival - now_epoch) / 60.0)
    else:
        time_to_arrival = max(0.0, _number(explicit_time_to_arrival))
    projection_window = min(time_to_arrival, 30.0)
    projected_drift = max(-15.0, min(15.0, velocity * projection_window))

    expected_arrival = base_expected_arrival
    expected_arrival += projected_drift * 60.0
    leg2_departure = _get_epoch(state, "leg2_dep_epoch", "leg2_departure_epoch", default=0.0)
    margin = (leg2_departure - (expected_arrival + mu * 60.0)) / 60.0
    p_miss = max(0.0, min(1.0, 1.0 - normal_cdf(margin / sigma_eff)))
    enter = _threshold(transfer_profile, fallback_gap_min)
    exit_risk = max(0.10, enter - 0.15)
    deescalations = int(state.get("consecutive_deescalations", 0))
    candidate = previous
    reason = "Risk state unchanged."

    confirmed_arrival = bool(
        observation.get("arrival_confirmed", observation.get("confirmed_arrival", False))
        or str(observation.get("feed_status", "")).lower() == "confirmed_arrived"
        or state.get("arrival_confirmed", False)
    )
    arrival_epoch = _get_epoch(observation, "actual_arr_epoch", "arrival_epoch")
    if arrival_epoch is None:
        arrival_epoch = expected_arrival if confirmed_arrival else None
    completed = bool(observation.get("completed", False) or state.get("completed", False))
    if previous in _TERMINAL_STATES:
        candidate = previous
        reason = "Trip is already terminal."
    elif completed:
        candidate, reason = "COMPLETED", "Trip completed."
    elif confirmed_arrival and arrival_epoch is not None and arrival_epoch + min_walk * 60.0 > leg2_departure:
        candidate, reason = "MISSED", "Confirmed arrival leaves insufficient time for the minimum transfer walk."
    elif confirmed_arrival:
        candidate, reason = "COMPLETED", "Confirmed arrival leaves enough time to complete the transfer."
    elif previous == "WATCHING":
        deescalations = 0
        if p_miss >= 0.70:
            candidate, reason = "CRITICAL", "Miss probability crossed the critical threshold."
        elif p_miss >= enter:
            candidate, reason = "AT_RISK", "Miss probability crossed the consequence-aware risk threshold."
    elif previous == "AT_RISK":
        if p_miss >= 0.70:
            candidate, deescalations, reason = "CRITICAL", 0, "Risk escalated to critical."
        elif p_miss <= exit_risk:
            deescalations += 1
            if deescalations >= 2:
                candidate, deescalations, reason = "WATCHING", 0, "Risk remained below the exit threshold for two polls."
            else:
                reason = "First low-risk poll; awaiting confirmation before recovery."
        else:
            deescalations = 0
    elif previous == "CRITICAL":
        if p_miss <= 0.50:
            deescalations += 1
            if deescalations >= 2:
                candidate = "AT_RISK" if p_miss >= enter else "WATCHING"
                deescalations = 0
                reason = "Critical risk remained below the exit threshold for two polls."
            else:
                reason = "First critical de-escalation poll; awaiting confirmation."
        else:
            deescalations = 0

    in_final_window = (leg2_departure - now_epoch) <= 90.0 * 60.0 and leg2_departure >= now_epoch
    feed_stale = staleness >= 20.0 and in_final_window
    stale_sent = bool(state.get("stale_alert_sent_episode", False))
    if staleness < 20.0:
        stale_sent = False
    stale_due = feed_stale and not stale_sent

    alert_type = None
    if candidate == "MISSED" and previous != "MISSED":
        alert_type = "MISSED"
    elif candidate == "CRITICAL" and previous != "CRITICAL":
        alert_type = "CRITICAL"
    elif candidate == "AT_RISK" and previous != "AT_RISK":
        alert_type = "AT_RISK"
    elif candidate in ("WATCHING", "AT_RISK") and candidate != previous:
        alert_type = "RECOVERED"
    elif stale_due and candidate == previous:
        alert_type = "FEED_STALE"

    decision = "NO_ACTION"
    last_alert_epoch = _get_epoch(state, "last_alert_epoch")
    last_alert_state = state.get("last_alert_state")
    last_p_miss = _number(state.get("last_p_miss", p_miss))
    escalated = candidate in ("AT_RISK", "CRITICAL", "MISSED") and (
        previous == "WATCHING" or (previous == "AT_RISK" and candidate == "CRITICAL")
        or candidate == "MISSED"
    )
    if alert_type is not None:
        if alert_type == "FEED_STALE":
            decision = "SENT"
            stale_sent = True
        else:
            cooldown = max(0.0, _number(settings.get("cooldown_seconds", 900), 900))
            cooldown_active = (
                last_alert_epoch is not None
                and now_epoch - last_alert_epoch < cooldown
                and last_alert_state == candidate
            )
            probability_jump = p_miss - last_p_miss >= 0.20
            if escalated or probability_jump or not cooldown_active:
                decision = "SENT"
            elif deescalations > 0 and candidate == previous:
                decision = "SUPPRESSED_HYSTERESIS"
                alert_type = None
            else:
                decision = "SUPPRESSED_COOLDOWN"
                alert_type = None
        if decision == "SENT" and alert_type != "FEED_STALE":
            state["last_alert_epoch"] = now_epoch
            state["last_alert_state"] = candidate
            state["last_p_miss"] = p_miss
    elif deescalations > 0 and candidate == previous:
        decision = "SUPPRESSED_HYSTERESIS"
    if stale_due and alert_type not in (None, "FEED_STALE") and decision == "SENT":
        # A risk alert takes precedence; leave the stale episode pending for the next poll.
        stale_sent = bool(state.get("stale_alert_sent_episode", False))

    terminal = candidate in _TERMINAL_STATES
    minutes_to_departure = (leg2_departure - now_epoch) / 60.0
    if terminal:
        next_poll = None
    elif minutes_to_departure <= 30.0 or candidate in ("AT_RISK", "CRITICAL"):
        next_poll = 120
    elif minutes_to_departure <= 90.0:
        next_poll = 300
    elif minutes_to_departure > 180.0:
        next_poll = 1800
    else:
        next_poll = 600

    state["alert_state"] = candidate
    state["consecutive_deescalations"] = deescalations
    state["stale_alert_sent_episode"] = stale_sent
    state["last_p_miss"] = p_miss
    state["last_confirmed_epoch"] = last_confirmed
    state["confirmed_pings"] = pings
    state["expected_arr_epoch"] = expected_arrival
    if candidate in _TERMINAL_STATES:
        state["completed"] = candidate == "COMPLETED"
    if decision == "SENT" and alert_type == "FEED_STALE":
        state["stale_alert_sent_episode"] = True

    return {
        "alert_state": candidate,
        "prev_state": previous,
        "alert_type": alert_type,
        "p_miss": p_miss,
        "margin_min": margin,
        "sigma_eff": sigma_eff,
        "mu_buf_min": mu,
        "sigma_buf_min": sigma_buf,
        "staleness_min": staleness,
        "feed_stale": feed_stale,
        "delay_velocity": velocity,
        "projected_drift_min": projected_drift,
        "expected_arr_epoch": expected_arrival,
        "at_risk_threshold": enter,
        "decision": decision,
        "reason": reason,
        "next_poll_seconds": next_poll,
        "consecutive_deescalations": deescalations,
        "updated_trip_state": state,
    }


def rank_fallbacks(expected_arr_epoch, mu_buf_min, candidates, transfer_profile=None,
                   station_graph=None, from_pf=None, sigma_eff_min=6.0, top_k=3) -> list:
    """Filter departed services and rank remaining options by catch likelihood and wait."""
    earliest = _number(expected_arr_epoch) + max(0.0, _number(mu_buf_min)) * 60.0
    sigma = max(0.5, _number(sigma_eff_min, 6.0))
    ranked = []
    for candidate in candidates or []:
        if not isinstance(candidate, dict):
            continue
        departure = _get_epoch(candidate, "dep_epoch", "departure_epoch", "departure_at_epoch")
        if departure is None or departure < earliest:
            continue
        item = dict(candidate)
        margin = (departure - earliest) / 60.0
        item["catch_probability"] = max(0.0, min(1.0, normal_cdf(margin / sigma)))
        item["wait_min"] = max(0.0, (departure - _number(expected_arr_epoch)) / 60.0)
        if station_graph and from_pf is not None and candidate.get("platform") is not None:
            route = compute_shortest_path(
                station_graph, from_pf, candidate["platform"],
                profile=transfer_profile if isinstance(transfer_profile, str) else "solo",
            )
            item["transfer_walk_min"] = route["mu_buf_min"]
        ranked.append(item)
    ranked.sort(key=lambda item: (
        -item["catch_probability"],
        item["wait_min"],
        _number(item.get("transfer_walk_min", 0.0)),
    ))
    return ranked[:max(0, int(top_k))]


def compute_fallback_gap_min(leg2_dep_epoch, ranked_fallbacks) -> Optional[float]:
    """Return the wait from the original departure to the first ranked backup."""
    if not ranked_fallbacks:
        return None
    first = ranked_fallbacks[0]
    departure = _get_epoch(first, "dep_epoch", "departure_epoch", "departure_at_epoch")
    if departure is None:
        return None
    return max(0.0, (departure - _number(leg2_dep_epoch)) / 60.0)


def evaluate_naive(trip_state, ping, buffer_min=10.0) -> dict:
    """Evaluate the legacy fixed-buffer rule without hysteresis or cooldown."""
    state = dict(trip_state or {})
    observation = dict(ping or {})
    previous = str(state.get("alert_state", state.get("state", "WATCHING")))
    if previous in _TERMINAL_STATES:
        return {
            "alert_state": previous,
            "alert_fired": False,
            "alert_type": None,
            "margin_min": 0.0,
            "decision": "NO_ACTION",
            "reason": "Trip is already terminal.",
            "updated_naive_state": state,
        }
    expected = _get_epoch(
        observation, "expected_arr_epoch",
        default=_get_epoch(state, "scheduled_arr_epoch", "expected_arr_epoch", default=0.0)
        + _number(observation.get("delay_min", 0.0)) * 60.0,
    )
    departure = _get_epoch(state, "leg2_dep_epoch", "leg2_departure_epoch", default=0.0)
    margin = (departure - (expected + _number(buffer_min) * 60.0)) / 60.0
    risk = margin <= 0.0
    current = "AT_RISK" if risk else "WATCHING"
    fired = risk
    alert_type = "AT_RISK" if fired else ("RECOVERED" if previous == "AT_RISK" else None)
    if alert_type == "RECOVERED":
        fired = True
    decision = "SENT" if fired else "NO_ACTION"
    updated = dict(state)
    updated["alert_state"] = current
    return {
        "alert_state": current,
        "alert_fired": fired,
        "alert_type": alert_type,
        "margin_min": margin,
        "decision": decision,
        "reason": "Fixed 10-minute buffer is breached." if risk else "Fixed buffer remains clear.",
        "updated_naive_state": updated,
    }
