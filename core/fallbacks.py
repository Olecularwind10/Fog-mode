"""
Fog Mode — Ranked Fallback & Recovery Planner (Module D).

Pure Python (stdlib only: math, json, pathlib, typing). Zero boto3.
Finds candidate backup trains departing after (mu_arr_1 + mu_buf) and ranks them by:
  - Catch probability (55% weight, using exact P_miss math)
  - Extra wait time comfort (30% weight)
  - Platform transfer ease (15% weight, using station_graph Dijkstra)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.decision_engine import compute_p_miss, format_clock_min
from core.station_graph import compute_route, load_stations

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"

WEIGHT_CATCH = 0.55
WEIGHT_WAIT = 0.30
WEIGHT_EASE = 0.15


def load_trains_seed(path: Optional[Path] = None) -> Dict[str, Any]:
    """Load trains_seed.json."""
    target = Path(path) if path else DEFAULT_DATA_DIR / "trains_seed.json"
    with target.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _extract_trains_list(trains_seed: Any) -> List[Dict[str, Any]]:
    if isinstance(trains_seed, dict):
        return list(trains_seed.get("trains", []))
    if isinstance(trains_seed, list):
        return list(trains_seed)
    return []


def _parse_hhmm_to_min(hhmm: str, day_offset: int = 0) -> float:
    parts = str(hhmm).strip().split(":")
    hh = int(parts[0])
    mm = int(parts[1])
    return float(day_offset * 1440 + hh * 60 + mm)


def _wait_comfort_score(extra_wait_min: float) -> float:
    """
    Score extra wait time in [0.05, 1.0]:
      - 0..45 min extra wait -> 0.90..1.00 (ideal)
      - 45..180 min -> gentle linear decline to 0.55
      - 180..480 min -> decline to 0.15
      - > 480 min -> 0.05 floor
    """
    w = max(0.0, float(extra_wait_min))
    if w <= 45.0:
        return round(1.0 - 0.10 * (w / 45.0), 3)
    if w <= 180.0:
        return round(0.90 - 0.35 * ((w - 45.0) / 135.0), 3)
    if w <= 480.0:
        return round(0.55 - 0.40 * ((w - 180.0) / 300.0), 3)
    return 0.05


def _find_stop(train: Dict[str, Any], station_code: str) -> Optional[Dict[str, Any]]:
    target = station_code.upper()
    for stop in train.get("stops", []):
        if str(stop.get("station_code", "")).upper() == target:
            return stop
    return None


def _can_reach_destination(train: Dict[str, Any], from_station: str, dest_code: str) -> bool:
    """Return True if dest_code appears AFTER from_station in the train's stops list."""
    src = from_station.upper()
    dst = dest_code.upper()
    seen_src = False
    for stop in train.get("stops", []):
        code = str(stop.get("station_code", "")).upper()
        if code == src:
            seen_src = True
            continue
        if seen_src and code == dst:
            return True
    return False


def find_and_rank_fallbacks(
    transfer_station: str,
    leg1_mu_arr_min: float,
    leg1_sigma_eff_min: float,
    leg2_train_no: str,
    destination_code: str,
    trains_seed: Any,
    stations_data: Optional[Dict[str, Dict[str, Any]]] = None,
    profile: str = "solo",
    familiar: bool = True,
    fog_level: Optional[Any] = "moderate",
    hour_ist: Optional[int] = None,
    from_pf: str = "2",
    leg2_sched_dep_min: Optional[float] = None,
    max_window_min: float = 720.0,
    max_results: int = 4,
    allow_next_day_wrap: bool = True,
) -> Dict[str, Any]:
    """
    Query and rank fallback Leg-2 trains departing after mu_arr_1 + mu_buf.

    Returns:
      {
        "fallbacks": [ ... sorted highest rank_score first ... ],
        "fallback_gap_min": float | None,
        "is_last_train": bool,
        "urgency_note": str,
      }
    """
    stn = str(transfer_station).upper()
    dst = str(destination_code).upper()
    orig_t2 = str(leg2_train_no).strip()
    trains = _extract_trains_list(trains_seed)

    if stations_data is None:
        stations_data = load_stations()

    candidates: List[Dict[str, Any]] = []
    anchor_dep = float(leg2_sched_dep_min) if leg2_sched_dep_min is not None else float(leg1_mu_arr_min)

    for train in trains:
        tno = str(train.get("train_no", "")).strip()
        if tno == orig_t2:
            continue
        if not _can_reach_destination(train, stn, dst):
            continue

        stop = _find_stop(train, stn)
        if not stop or not stop.get("dep_time"):
            continue

        raw_dep_min = _parse_hhmm_to_min(stop["dep_time"], int(stop.get("day_offset", 0)))
        dep_min = raw_dep_min

        # If wrap is allowed and train's base schedule time looks earlier than arrival,
        # consider tomorrow's service (+1440 min) so overnight fog connections find morning backups.
        if dep_min < leg1_mu_arr_min - 5.0 and allow_next_day_wrap:
            dep_min += 1440.0

        # Ignore backups beyond search window or already departed
        if dep_min < leg1_mu_arr_min or (dep_min - leg1_mu_arr_min) > max_window_min:
            continue

        to_pf = str(stop.get("platform", "1"))
        route = compute_route(
            station_code=stn,
            from_pf=from_pf,
            to_pf=to_pf,
            profile=profile,
            stations_data=stations_data,
            familiar=familiar,
            fog_level=fog_level,
            hour_ist=hour_ist if hour_ist is not None else int(dep_min // 60) % 24,
        )

        mu_buf = route["mu_buf_min"]
        sigma_buf = route["sigma_buf_min"]
        margin_min = dep_min - leg1_mu_arr_min - mu_buf

        # Must depart after mu_arr_1 + mu_buf (allow tiny -2 min slack only to rank low if close)
        if dep_min < leg1_mu_arr_min + mu_buf - 2.0:
            continue

        combined_sigma = math.sqrt(max(0.5, float(leg1_sigma_eff_min)) ** 2 + sigma_buf ** 2)
        p_miss = compute_p_miss(margin_min, combined_sigma)
        catch_prob = round(1.0 - p_miss, 4)

        extra_wait_min = max(0.0, dep_min - anchor_dep)
        wait_from_arr_min = max(0.0, dep_min - leg1_mu_arr_min)
        wait_score = _wait_comfort_score(extra_wait_min)
        ease_score = float(route["transfer_ease_score"])

        # Avoid recommending another ultra-tight sprint if comfortable options exist
        sprint_penalty = 0.08 if margin_min < 8.0 else 0.0

        raw_score = (
            WEIGHT_CATCH * catch_prob
            + WEIGHT_WAIT * wait_score
            + WEIGHT_EASE * ease_score
            - sprint_penalty
        )
        rank_score = round(max(0.0, min(100.0, raw_score * 100.0)), 1)

        candidates.append({
            "train_no": tno,
            "train_name": train.get("train_name", tno),
            "train_type": train.get("train_type", "Express"),
            "transfer_station": stn,
            "destination_code": dst,
            "dep_time": format_clock_min(dep_min),
            "dep_min": round(dep_min, 1),
            "platform": to_pf,
            "mu_buf_min": round(mu_buf, 2),
            "sigma_buf_min": round(sigma_buf, 2),
            "margin_min": round(margin_min, 2),
            "sigma_eff": round(combined_sigma, 2),
            "p_miss": p_miss,
            "catch_prob": catch_prob,
            "extra_wait_min": round(extra_wait_min, 1),
            "wait_from_arr_min": round(wait_from_arr_min, 1),
            "transfer_ease_score": ease_score,
            "is_step_free": bool(route["uses_step_free_only"]),
            "route_summary": route["route_summary"],
            "is_next_day": dep_min >= 1440.0,
            "rank_score": rank_score,
            "reason": (
                f"{int(round(catch_prob * 100))}% catch chance, "
                f"+{int(round(extra_wait_min))} min extra wait, "
                f"PF {from_pf} → PF {to_pf} ({mu_buf:.0f} min walk)"
            ),
        })

    # Rank highest composite score first, breaking ties by higher catch_prob then shorter wait
    candidates.sort(key=lambda c: (-c["rank_score"], -c["catch_prob"], c["extra_wait_min"]))
    top = candidates[:max_results]

    # Pick fallback_gap_min using the earliest viable backup with >= 60% catch chance
    viable = [c for c in candidates if c["catch_prob"] >= 0.60]
    gap_summary = summarize_fallback_gap(viable[0]["extra_wait_min"] if viable else None)

    return {
        "fallbacks": top,
        "fallback_gap_min": gap_summary["fallback_gap_min"],
        "is_last_train": gap_summary["is_last_train"],
        "urgency_note": gap_summary["urgency_note"],
    }


def summarize_fallback_gap(fallback_gap_min: Optional[float]) -> Dict[str, Any]:
    """Translate fallback gap into consequence-aware urgency metadata."""
    if fallback_gap_min is None:
        return {
            "fallback_gap_min": None,
            "is_last_train": True,
            "urgency_note": "No viable backup train found tonight — thresholds tightened by -5% for earlier warning.",
        }
    gap = round(float(fallback_gap_min), 1)
    if gap >= 180.0:
        return {
            "fallback_gap_min": gap,
            "is_last_train": False,
            "urgency_note": f"Next backup is {int(round(gap))} min later (≥3 hr gap) — thresholds tightened by -4%.",
        }
    if gap <= 20.0:
        return {
            "fallback_gap_min": gap,
            "is_last_train": False,
            "urgency_note": f"Frequent backup just {int(round(gap))} min later — thresholds relaxed by +5% to avoid panic.",
        }
    return {
        "fallback_gap_min": gap,
        "is_last_train": False,
        "urgency_note": f"Backup available {int(round(gap))} min later — standard balanced thresholds active.",
    }
