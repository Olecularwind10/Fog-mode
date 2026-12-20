"""
Fog Mode — Profile-aware Station Graph & Dynamic Transfer Buffer.

Pure Python (stdlib only: heapq, json, math, pathlib, typing). Zero boto3.
Single source of truth for:
  1. Dijkstra shortest-path routing across illustrative junction schematics
  2. Step-free filtering for heavy_luggage / senior / lift_only profiles
  3. Dynamic transfer buffer (mu_buf_min, sigma_buf_min) for decision_engine.py
  4. Unmapped station fallback heuristics (same_platform / adjacent_fob / far_fob)
"""

from __future__ import annotations

import heapq
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Profile & multiplier definitions (matches README Module A & Module B)
# ---------------------------------------------------------------------------

PROFILES: Dict[str, Dict[str, Any]] = {
    "solo": {
        "id": "solo",
        "label": "Solo / light bag",
        "short_label": "Solo",
        "require_step_free": False,
        "pace_multiplier": 1.00,
        "access_offset_min": 0.0,
        "sigma_buf_base": 1.20,
        "description": "Can use stairs, escalators, and lifts at normal walking pace.",
    },
    "heavy_luggage": {
        "id": "heavy_luggage",
        "label": "Heavy luggage",
        "short_label": "Heavy Bag",
        "require_step_free": True,
        "pace_multiplier": 1.25,
        "access_offset_min": 1.5,
        "sigma_buf_base": 2.00,
        "description": "Avoids stairs; prefers lifts, ramps, and escalators with extra clearance.",
    },
    "senior": {
        "id": "senior",
        "label": "Senior / slow pace",
        "short_label": "Senior",
        "require_step_free": True,
        "pace_multiplier": 1.40,
        "access_offset_min": 2.0,
        "sigma_buf_base": 2.50,
        "description": "Step-free routes only with slower walking speed and comfort buffer.",
    },
    "lift_only": {
        "id": "lift_only",
        "label": "Step-free / lift-only",
        "short_label": "Lift-Only",
        "require_step_free": True,
        "pace_multiplier": 1.30,
        "access_offset_min": 2.0,
        "sigma_buf_base": 2.20,
        "description": "Strictly avoids stairs; uses step-free lifts and ramps with elevator wait allowance.",
    },
}

FOG_MULTIPLIERS: Dict[str, float] = {
    "clear": 1.00,
    "light": 1.08,
    "moderate": 1.15,
    "dense": 1.25,
}

# Unmapped station fallback base walking minutes (README Module B)
HEURISTIC_WALK_MIN: Dict[str, float] = {
    "same_platform": 2.0,
    "adjacent_fob": 5.5,
    "far_fob": 9.5,
}

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def normalize_profile(profile: Optional[str]) -> str:
    """Normalize profile aliases safely to one of the 4 canonical IDs."""
    if not profile:
        return "solo"
    key = profile.strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "solo": "solo",
        "light": "solo",
        "light_bag": "solo",
        "solo_light": "solo",
        "heavy": "heavy_luggage",
        "heavy_bag": "heavy_luggage",
        "heavy_luggage": "heavy_luggage",
        "luggage": "heavy_luggage",
        "senior": "senior",
        "slow": "senior",
        "slow_pace": "senior",
        "elderly": "senior",
        "lift": "lift_only",
        "lift_only": "lift_only",
        "step_free": "lift_only",
        "wheelchair": "lift_only",
        "accessible": "lift_only",
    }
    return aliases.get(key, "solo")


def get_fog_multiplier(fog_level: Optional[Any] = "moderate") -> Tuple[str, float]:
    """Return (label, multiplier) from either a fog label or numeric multiplier."""
    if isinstance(fog_level, (int, float)):
        mult = max(0.9, min(1.6, float(fog_level)))
        if mult >= 1.20:
            label = "dense"
        elif mult >= 1.12:
            label = "moderate"
        elif mult >= 1.04:
            label = "light"
        else:
            label = "clear"
        return label, round(mult, 3)

    key = str(fog_level or "moderate").strip().lower()
    if key in FOG_MULTIPLIERS:
        return key, FOG_MULTIPLIERS[key]
    return "moderate", FOG_MULTIPLIERS["moderate"]


def get_crowd_multiplier(
    hour_ist: Optional[int] = None,
    crowd_multiplier: Optional[float] = None,
) -> float:
    """Compute peak-hour station crowd multiplier (IST 0-23)."""
    if crowd_multiplier is not None:
        return round(max(0.85, min(1.60, float(crowd_multiplier))), 3)
    if hour_ist is None:
        return 1.10  # mild default for busy Indian junctions
    h = int(hour_ist) % 24
    if 7 <= h <= 10:
        return 1.20  # morning rush
    if 17 <= h <= 21:
        return 1.25  # evening peak
    if h >= 23 or h <= 5:
        return 0.95  # late night / early dawn (lighter crowd, fog affects visibility)
    return 1.00


def load_stations(path: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Load stations.json keyed by uppercase station_code."""
    target = Path(path) if path else DEFAULT_DATA_DIR / "stations.json"
    with target.open("r", encoding="utf-8") as fh:
        raw = json.load(fh)

    if isinstance(raw, dict) and "stations" in raw:
        items = raw["stations"]
    elif isinstance(raw, list):
        items = raw
    elif isinstance(raw, dict):
        return {k.upper(): v for k, v in raw.items()}
    else:
        raise ValueError(f"Unsupported stations.json format in {target}")

    stations = {s["station_code"].upper(): s for s in items}
    # The demo overlay retains the legacy NDLS topology and adds coach positions.
    overlay = DEFAULT_DATA_DIR / "demo_station_graphs.json"
    if path is None and overlay.exists():
        with overlay.open(encoding="utf-8") as fh:
            for station in json.load(fh)["stations"]:
                stations[station["station_code"].upper()] = station
    return stations


def _parse_platform_number(pf: Any) -> Optional[int]:
    digits = "".join(ch for ch in str(pf or "") if ch.isdigit())
    return int(digits) if digits else None


def _normalize_platform_str(pf: Any) -> str:
    s = str(pf or "").strip().upper()
    if s.startswith("PF"):
        s = s[2:].strip()
    return s


def _find_platform_node(nodes: List[Dict[str, Any]], pf: str) -> Optional[Dict[str, Any]]:
    target = _normalize_platform_str(pf)
    for node in nodes:
        if node.get("type") == "platform" and _normalize_platform_str(node.get("platform")) == target:
            return node
    # Fallback: match by node id like PF2
    for node in nodes:
        if node.get("id", "").upper() == f"PF{target}":
            return node
    return None


def _build_adjacency(
    edges: List[Dict[str, Any]],
    require_step_free: bool,
    crowd_multiplier: float,
) -> Tuple[Dict[str, List[Tuple[str, float, Dict[str, Any]]]], List[str]]:
    """
    Build undirected adjacency list for Dijkstra.
    Returns (adj, dimmed_edge_ids).
    """
    adj: Dict[str, List[Tuple[str, float, Dict[str, Any]]]] = {}
    dimmed: List[str] = []
    # Edge crowd factor gets stronger during peak hours
    peak_blend = max(0.25, min(1.5, (crowd_multiplier - 0.85) / 0.35))

    for edge in edges:
        edge_id = edge["id"]
        is_step_free = bool(edge.get("step_free", True))
        if require_step_free and not is_step_free:
            dimmed.append(edge_id)
            continue

        base_walk = float(edge["walk_min"])
        crowd_factor = float(edge.get("crowd_factor", 1.0))
        weight = base_walk * (1.0 + (crowd_factor - 1.0) * peak_blend)
        weight = max(0.1, weight)

        src = edge["source"]
        dst = edge["target"]
        adj.setdefault(src, []).append((dst, weight, edge))
        adj.setdefault(dst, []).append((src, weight, edge))

    return adj, dimmed


def _dijkstra(
    adj: Dict[str, List[Tuple[str, float, Dict[str, Any]]]],
    start_id: str,
    goal_id: str,
) -> Optional[Tuple[List[str], List[Dict[str, Any]], float]]:
    """Standard heapq Dijkstra returning (node_ids, edge_dicts, raw_walk_min)."""
    if start_id == goal_id:
        return [start_id], [], 0.0

    # Priority queue entries: (weighted_cost, tie_breaker, node_id)
    pq: List[Tuple[float, int, str]] = [(0.0, 0, start_id)]
    dist: Dict[str, float] = {start_id: 0.0}
    prev_node: Dict[str, str] = {}
    prev_edge: Dict[str, Dict[str, Any]] = {}
    visited = set()
    counter = 1

    while pq:
        cost, _, u = heapq.heappop(pq)
        if u in visited:
            continue
        visited.add(u)
        if u == goal_id:
            break

        for v, weight, edge in adj.get(u, []):
            if v in visited:
                continue
            new_cost = cost + weight
            if new_cost < dist.get(v, math.inf):
                dist[v] = new_cost
                prev_node[v] = u
                prev_edge[v] = edge
                heapq.heappush(pq, (new_cost, counter, v))
                counter += 1

    if goal_id not in dist:
        return None

    node_path: List[str] = []
    edge_path: List[Dict[str, Any]] = []
    cur = goal_id
    while cur != start_id:
        node_path.append(cur)
        edge_path.append(prev_edge[cur])
        cur = prev_node[cur]
    node_path.append(start_id)
    node_path.reverse()
    edge_path.reverse()

    raw_walk_min = sum(float(e["walk_min"]) for e in edge_path)
    return node_path, edge_path, round(raw_walk_min, 2)


# ---------------------------------------------------------------------------
# Buffer & Route Computation (Public API)
# ---------------------------------------------------------------------------

def compute_transfer_buffer(
    raw_walk_min: float,
    profile: str = "solo",
    familiar: bool = True,
    fog_level: Optional[Any] = "moderate",
    hour_ist: Optional[int] = None,
    crowd_multiplier: Optional[float] = None,
    step_free_fallback_used: bool = False,
) -> Dict[str, Any]:
    """
    Compute dynamic transfer buffer (mu_buf_min, sigma_buf_min) from base walk time.

    Formula:
      effective_walk = raw_walk_min * pace_multiplier * crowd_multiplier * fog_multiplier
      mu_buf_min     = effective_walk + access_offset_min + wayfinding_offset_min
      sigma_buf_min  = sqrt((sigma_buf_base * fog_multiplier)^2
                            + (0.12 * effective_walk)^2
                            + wayfinding_sigma^2)
    """
    prof_id = normalize_profile(profile)
    prof = PROFILES[prof_id]
    fog_label, fog_mult = get_fog_multiplier(fog_level)
    crowd_mult = get_crowd_multiplier(hour_ist=hour_ist, crowd_multiplier=crowd_multiplier)

    wayfinding_offset = 0.0 if familiar else 2.5
    wayfinding_sigma = 0.0 if familiar else 0.8
    fallback_penalty = 3.0 if step_free_fallback_used else 0.0

    effective_walk = raw_walk_min * prof["pace_multiplier"] * crowd_mult * fog_mult
    mu_buf = effective_walk + prof["access_offset_min"] + wayfinding_offset + fallback_penalty
    sigma_buf = math.sqrt(
        (prof["sigma_buf_base"] * fog_mult) ** 2
        + (0.12 * effective_walk) ** 2
        + wayfinding_sigma ** 2
    )

    return {
        "mu_buf_min": round(mu_buf, 2),
        "sigma_buf_min": round(max(0.8, sigma_buf), 2),
        "effective_walk_min": round(effective_walk, 2),
        "multipliers": {
            "pace": prof["pace_multiplier"],
            "crowd": crowd_mult,
            "fog": fog_mult,
            "fog_label": fog_label,
            "access_offset_min": prof["access_offset_min"],
            "wayfinding_offset_min": wayfinding_offset,
            "fallback_penalty_min": fallback_penalty,
        },
    }


def _heuristic_route(
    station_code: str,
    from_pf: str,
    to_pf: str,
    profile: str,
    familiar: bool,
    fog_level: Optional[Any],
    hour_ist: Optional[int],
    crowd_multiplier: Optional[float],
    reason: str = "Schematic map coming soon — using platform distance heuristic.",
) -> Dict[str, Any]:
    """Unmapped station / missing platform fallback heuristic (README Module B)."""
    prof_id = normalize_profile(profile)
    prof = PROFILES[prof_id]

    pf_a = _parse_platform_number(from_pf)
    pf_b = _parse_platform_number(to_pf)
    if _normalize_platform_str(from_pf) == _normalize_platform_str(to_pf):
        heuristic_type = "same_platform"
    elif pf_a is not None and pf_b is not None and abs(pf_b - pf_a) <= 2:
        heuristic_type = "adjacent_fob"
    else:
        heuristic_type = "far_fob"

    raw_walk = HEURISTIC_WALK_MIN[heuristic_type]
    buf = compute_transfer_buffer(
        raw_walk_min=raw_walk,
        profile=prof_id,
        familiar=familiar,
        fog_level=fog_level,
        hour_ist=hour_ist,
        crowd_multiplier=crowd_multiplier,
    )

    ease_map = {"same_platform": 1.0, "adjacent_fob": 0.72, "far_fob": 0.45}
    route_label = {
        "same_platform": f"Same platform transfer (PF {from_pf})",
        "adjacent_fob": f"Adjacent foot overbridge (PF {from_pf} → PF {to_pf})",
        "far_fob": f"Far foot overbridge transfer (PF {from_pf} → PF {to_pf})",
    }[heuristic_type]

    return {
        "station_code": station_code.upper(),
        "station_name": station_code.upper(),
        "is_illustrative": True,
        "schematic_note": reason,
        "from_pf": _normalize_platform_str(from_pf),
        "to_pf": _normalize_platform_str(to_pf),
        "profile": prof_id,
        "profile_label": prof["label"],
        "familiar": bool(familiar),
        "svg_viewbox": {"width": 920, "height": 420},
        "nodes": [],
        "edges": [],
        "shortest_path_ids": [],
        "shortest_path_edges": [],
        "dimmed_edge_ids": [],
        "uses_step_free_only": bool(prof["require_step_free"]),
        "step_free_fallback_used": False,
        "raw_walk_min": raw_walk,
        "mu_buf_min": buf["mu_buf_min"],
        "sigma_buf_min": buf["sigma_buf_min"],
        "is_fallback_heuristic": True,
        "heuristic_type": heuristic_type,
        "transfer_ease_score": ease_map[heuristic_type],
        "route_summary": route_label,
        "multipliers": buf["multipliers"],
    }


def _compute_transfer_ease(
    mu_buf_min: float,
    uses_step_free_only: bool,
    is_same_platform: bool,
    edge_path: List[Dict[str, Any]],
) -> float:
    """Normalized transfer ease score in [0.1, 1.0] for fallback ranking."""
    if is_same_platform:
        return 1.0
    # Smooth decay from 0.95 at 3 min walk down to ~0.25 at 20 min walk
    time_score = max(0.15, min(0.95, 1.0 - (mu_buf_min - 2.0) / 24.0))
    stairs_count = sum(1 for e in edge_path if e.get("kind") == "stairs")
    stair_penalty = 0.0 if uses_step_free_only else min(0.15, stairs_count * 0.05)
    return round(max(0.1, min(1.0, time_score - stair_penalty)), 3)


def _format_route_summary(
    nodes_by_id: Dict[str, Dict[str, Any]],
    node_path: List[str],
    require_step_free: bool,
    is_same_platform: bool,
) -> str:
    if is_same_platform and node_path:
        label = nodes_by_id[node_path[0]].get("label", node_path[0])
        return f"Same platform ({label})"
    labels = [nodes_by_id[nid].get("label", nid) for nid in node_path if nid in nodes_by_id]
    suffix = " (step-free)" if require_step_free else " (fastest)"
    return " → ".join(labels) + suffix


def compute_route(
    station_code: str,
    from_pf: str,
    to_pf: str,
    profile: str = "solo",
    stations_data: Optional[Dict[str, Dict[str, Any]]] = None,
    familiar: bool = True,
    fog_level: Optional[Any] = "moderate",
    hour_ist: Optional[int] = None,
    crowd_multiplier: Optional[float] = None,
    from_position: str = "middle",
    to_position: str = "middle",
) -> Dict[str, Any]:
    """
    Compute the shortest accessible transfer route and dynamic buffer.
    Output schema matches the shared API contract for:
      GET /stations/{station_code}/map?from_pf=2&to_pf=6&profile=lift_only
    """
    code = str(station_code or "").strip().upper()
    prof_id = normalize_profile(profile)
    prof = PROFILES[prof_id]
    from_norm = _normalize_platform_str(from_pf)
    to_norm = _normalize_platform_str(to_pf)

    if stations_data is None:
        stations_data = load_stations()

    station = stations_data.get(code)
    if not station:
        return _heuristic_route(
            station_code=code,
            from_pf=from_norm,
            to_pf=to_norm,
            profile=prof_id,
            familiar=familiar,
            fog_level=fog_level,
            hour_ist=hour_ist,
            crowd_multiplier=crowd_multiplier,
        )

    nodes: List[Dict[str, Any]] = station.get("nodes", [])
    edges: List[Dict[str, Any]] = station.get("edges", [])
    nodes_by_id = {n["id"]: n for n in nodes}

    start_node = _find_platform_node(nodes, from_norm)
    end_node = _find_platform_node(nodes, to_norm)
    def position_node(platform_node, position):
        position = str(position).lower()
        if position not in {"front", "middle", "rear"}:
            raise ValueError("Position must be front, middle, or rear")
        if not platform_node or position == "middle":
            return platform_node
        return nodes_by_id.get(platform_node["id"] + "_" + position.upper())

    start_node = position_node(start_node, from_position)
    end_node = position_node(end_node, to_position)
    if not start_node or not end_node:
        return _heuristic_route(
            station_code=code,
            from_pf=from_norm,
            to_pf=to_norm,
            profile=prof_id,
            familiar=familiar,
            fog_level=fog_level,
            hour_ist=hour_ist,
            crowd_multiplier=crowd_multiplier,
            reason=f"Platform {from_norm} or {to_norm} not in schematic — using distance heuristic.",
        )

    crowd_mult = get_crowd_multiplier(hour_ist=hour_ist, crowd_multiplier=crowd_multiplier)
    require_step_free = bool(prof["require_step_free"])

    # Same-platform shortcut
    if start_node["id"] == end_node["id"]:
        _, dimmed_edges = _build_adjacency(edges, require_step_free, crowd_mult)
        raw_walk = 1.5
        buf = compute_transfer_buffer(
            raw_walk_min=raw_walk,
            profile=prof_id,
            familiar=familiar,
            fog_level=fog_level,
            hour_ist=hour_ist,
            crowd_multiplier=crowd_mult,
        )
        return {
            "station_code": code,
            "station_name": station.get("station_name", code),
            "is_illustrative": bool(station.get("is_illustrative", True)),
            "schematic_note": station.get(
                "schematic_note",
                "Illustrative schematic layout for demo purposes (not exact architectural scale).",
            ),
            "from_pf": from_norm,
            "to_pf": to_norm,
            "from_position": from_position,
            "to_position": to_position,
            "distance_m": 0,
            "profile": prof_id,
            "profile_label": prof["label"],
            "familiar": bool(familiar),
            "svg_viewbox": station.get("svg_viewbox", {"width": 920, "height": 420}),
            "nodes": nodes,
            "edges": edges,
            "shortest_path_ids": [start_node["id"]],
            "shortest_path_edges": [],
            "dimmed_edge_ids": dimmed_edges,
            "uses_step_free_only": require_step_free,
            "step_free_fallback_used": False,
            "raw_walk_min": raw_walk,
            "mu_buf_min": buf["mu_buf_min"],
            "sigma_buf_min": buf["sigma_buf_min"],
            "is_fallback_heuristic": False,
            "heuristic_type": None,
            "transfer_ease_score": 1.0,
            "route_summary": _format_route_summary(nodes_by_id, [start_node["id"]], require_step_free, True),
            "multipliers": buf["multipliers"],
        }

    # Primary Dijkstra run
    adj, dimmed_edges = _build_adjacency(edges, require_step_free, crowd_mult)
    result = _dijkstra(adj, start_node["id"], end_node["id"])
    step_free_fallback_used = False

    # Safety fallback if no strictly step-free path exists in graph
    if result is None and require_step_free:
        full_adj, _ = _build_adjacency(edges, False, crowd_mult)
        result = _dijkstra(full_adj, start_node["id"], end_node["id"])
        if result is not None:
            step_free_fallback_used = True

    if result is None:
        return _heuristic_route(
            station_code=code,
            from_pf=from_norm,
            to_pf=to_norm,
            profile=prof_id,
            familiar=familiar,
            fog_level=fog_level,
            hour_ist=hour_ist,
            crowd_multiplier=crowd_mult,
            reason="Disconnected path in schematic — using platform distance heuristic.",
        )

    node_path, edge_path, raw_walk = result
    buf = compute_transfer_buffer(
        raw_walk_min=raw_walk,
        profile=prof_id,
        familiar=familiar,
        fog_level=fog_level,
        hour_ist=hour_ist,
        crowd_multiplier=crowd_mult,
        step_free_fallback_used=step_free_fallback_used,
    )

    ease = _compute_transfer_ease(
        mu_buf_min=buf["mu_buf_min"],
        uses_step_free_only=(require_step_free and not step_free_fallback_used),
        is_same_platform=False,
        edge_path=edge_path,
    )

    return {
        "station_code": code,
        "station_name": station.get("station_name", code),
        "is_illustrative": bool(station.get("is_illustrative", True)),
        "schematic_note": station.get(
            "schematic_note",
            "Illustrative schematic layout for demo purposes (not exact architectural scale).",
        ),
        "from_pf": from_norm,
        "to_pf": to_norm,
        "from_position": from_position,
        "to_position": to_position,
        "distance_m": round(sum(float(e.get("distance_m", 0)) for e in edge_path), 1),
        "profile": prof_id,
        "profile_label": prof["label"],
        "familiar": bool(familiar),
        "svg_viewbox": station.get("svg_viewbox", {"width": 920, "height": 420}),
        "nodes": nodes,
        "edges": edges,
        "shortest_path_ids": node_path,
        "shortest_path_edges": [e["id"] for e in edge_path],
        "dimmed_edge_ids": dimmed_edges,
        "uses_step_free_only": (require_step_free and not step_free_fallback_used),
        "step_free_fallback_used": step_free_fallback_used,
        "raw_walk_min": raw_walk,
        "mu_buf_min": buf["mu_buf_min"],
        "sigma_buf_min": buf["sigma_buf_min"],
        "is_fallback_heuristic": False,
        "heuristic_type": None,
        "transfer_ease_score": ease,
        "route_summary": _format_route_summary(nodes_by_id, node_path, require_step_free and not step_free_fallback_used, False),
        "multipliers": buf["multipliers"],
    }
