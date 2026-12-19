"""
Fog Mode — Uncertainty & Hysteresis Decision Engine.

Pure Python (stdlib only: dataclasses, math, typing, json, pathlib). Zero boto3.
Implements:
  - Normal CDF miss probability: P_miss = 1 - Phi(M / sigma_eff) via math.erf
  - Staleness-aware variance sigma_eff = sqrt(sigma_delay^2 + sigma_buf^2 + sigma_stale^2)
  - Conservatively capped delay velocity (v_d) across last 3 confirmed pings
  - 4-state hysteresis machine: WATCHING -> AT_RISK -> CRITICAL -> MISSED (terminal)
  - Orthogonal FEED_STALE flag (fires once per dropout episode inside final 90 min)
  - Consequence-aware thresholds (fallback gap) & sensitivity (balanced | cautious)
  - Anti-spam 15-min cooldown (bypassed only on escalation or delta P_miss >= 0.20)
  - Adaptive EventBridge polling interval
  - 5 deterministic alert templates (AT_RISK, CRITICAL, FEED_STALE, RECOVERED, MISSED)
  - Naive 10-min baseline rule + run_replay() helper matching POST /replay/run
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.station_graph import compute_route, load_stations, normalize_profile

# ---------------------------------------------------------------------------
# Constants (locked with README Module C, D, E, F)
# ---------------------------------------------------------------------------

ALERT_STATES = ("WATCHING", "AT_RISK", "CRITICAL", "MISSED")
STATE_RANK = {"WATCHING": 0, "AT_RISK": 1, "CRITICAL": 2, "MISSED": 3}

DECISIONS = (
    "SENT",
    "SUPPRESSED_HYSTERESIS",
    "SUPPRESSED_COOLDOWN",
    "NO_ACTION",
)

ALERT_TYPES = ("AT_RISK", "CRITICAL", "FEED_STALE", "RECOVERED", "MISSED")

DEFAULT_THRESHOLDS: Dict[str, float] = {
    "at_risk_enter": 0.35,
    "at_risk_exit": 0.20,
    "critical_enter": 0.70,
    "critical_exit": 0.50,
}

HYSTERESIS_EXIT_STREAK_REQUIRED = 2
COOLDOWN_MIN = 15.0
DELTA_PMISS_BYPASS = 0.20

STALE_ALERT_THRESHOLD_MIN = 15.0
STALE_ALERT_WINDOW_MIN = 90.0  # only alert FEED_STALE inside final 90 min
STALE_GRACE_MIN = 3.0
STALE_VARIANCE_K = 1.25  # widens sigma_stale ~= 5.45 min at 22 min silent, 6.5 min at 30 min

VELOCITY_MIN_PINGS = 2
VELOCITY_MIN_SPAN_MIN = 5.0
VELOCITY_CAP_MIN = -0.15  # min/min (max recovery rate assumed)
VELOCITY_CAP_MAX = 0.25   # min/min (max delay-growth rate assumed)
VELOCITY_DAMPING = 0.45   # conservative damping on extrapolated drift
VELOCITY_HORIZON_CAP_MIN = 45.0

NAIVE_THRESHOLD_MIN = 10.0

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


# ---------------------------------------------------------------------------
# Serializable State (for DynamoDB / Replay loop)
# ---------------------------------------------------------------------------

@dataclass
class TripState:
    """Mutable per-trip state persisted across polls."""

    alert_state: str = "WATCHING"
    exit_streak: int = 0
    last_alert_time_min: Optional[float] = None
    last_alert_state: Optional[str] = None
    last_alert_p_miss: Optional[float] = None
    stale_alert_sent: bool = False
    feed_stale: bool = False
    last_confirmed_time_min: Optional[float] = None
    last_confirmed_delay_min: float = 0.0
    # List of [poll_time_min, delay_min] pairs (up to last 3 confirmed pings)
    recent_pings: List[List[float]] = field(default_factory=list)
    poll_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "alert_state": self.alert_state,
            "exit_streak": int(self.exit_streak),
            "last_alert_time_min": self.last_alert_time_min,
            "last_alert_state": self.last_alert_state,
            "last_alert_p_miss": self.last_alert_p_miss,
            "stale_alert_sent": bool(self.stale_alert_sent),
            "feed_stale": bool(self.feed_stale),
            "last_confirmed_time_min": self.last_confirmed_time_min,
            "last_confirmed_delay_min": float(self.last_confirmed_delay_min),
            "recent_pings": [[float(t), float(d)] for t, d in self.recent_pings[-3:]],
            "poll_count": int(self.poll_count),
        }

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "TripState":
        if not data:
            return cls()
        state = str(data.get("alert_state", "WATCHING")).upper()
        if state not in STATE_RANK:
            state = "WATCHING"
        raw_pings = data.get("recent_pings") or []
        pings = [[float(p[0]), float(p[1])] for p in raw_pings[-3:] if len(p) >= 2]
        return cls(
            alert_state=state,
            exit_streak=int(data.get("exit_streak", 0)),
            last_alert_time_min=None if data.get("last_alert_time_min") is None else float(data["last_alert_time_min"]),
            last_alert_state=data.get("last_alert_state"),
            last_alert_p_miss=None if data.get("last_alert_p_miss") is None else float(data["last_alert_p_miss"]),
            stale_alert_sent=bool(data.get("stale_alert_sent", False)),
            feed_stale=bool(data.get("feed_stale", False)),
            last_confirmed_time_min=None if data.get("last_confirmed_time_min") is None else float(data["last_confirmed_time_min"]),
            last_confirmed_delay_min=float(data.get("last_confirmed_delay_min", 0.0)),
            recent_pings=pings,
            poll_count=int(data.get("poll_count", 0)),
        )


# ---------------------------------------------------------------------------
# Core Math Functions
# ---------------------------------------------------------------------------

def normal_cdf(z: float) -> float:
    """Standard normal CDF Phi(z) using pure-Python math.erf."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def compute_p_miss(margin_min: float, sigma_eff: float) -> float:
    """Compute miss probability P_miss = 1 - Phi(margin_min / sigma_eff)."""
    safe_sigma = max(0.5, float(sigma_eff))
    p = 1.0 - normal_cdf(float(margin_min) / safe_sigma)
    return round(max(0.0, min(1.0, p)), 4)


def compute_sigma_eff(
    sigma_delay_min: float,
    sigma_buf_min: float,
    stale_min: float,
    grace_min: float = STALE_GRACE_MIN,
    stale_k: float = STALE_VARIANCE_K,
) -> Dict[str, float]:
    """
    Combine historical delay jitter, walking jitter, and staleness penalty in quadrature.
    Widens visibly as confirmed GPS updates go silent.
    """
    s_delay = max(0.5, float(sigma_delay_min))
    s_buf = max(0.5, float(sigma_buf_min))
    s_stale = stale_k * math.sqrt(max(0.0, float(stale_min) - grace_min))
    s_eff = math.sqrt(s_delay ** 2 + s_buf ** 2 + s_stale ** 2)
    return {
        "sigma_delay_min": round(s_delay, 2),
        "sigma_buf_min": round(s_buf, 2),
        "sigma_stale_min": round(s_stale, 2),
        "sigma_eff": round(max(0.5, s_eff), 2),
    }


def compute_delay_velocity(recent_pings: List[List[float]]) -> float:
    """
    Conservatively capped delay velocity v_d (min delay change per min elapsed)
    over the last 3 confirmed pings. Uses ordinary least-squares slope when
    3 points are available and suppresses alternating oscillation so noisy GPS
    bounces do not fake sudden acceleration or recovery.
    """
    pts = recent_pings[-3:]
    if len(pts) < VELOCITY_MIN_PINGS:
        return 0.0

    dt_span = pts[-1][0] - pts[0][0]
    if dt_span < VELOCITY_MIN_SPAN_MIN:
        return 0.0

    if len(pts) == 2:
        raw_slope = (pts[1][1] - pts[0][1]) / dt_span
    else:
        # Reject alternating zig-zag pings (e.g. 20 -> 28 -> 20 or 29 -> 17 -> 26)
        step1 = pts[1][1] - pts[0][1]
        step2 = pts[2][1] - pts[1][1]
        if step1 * step2 < 0 and min(abs(step1), abs(step2)) >= 3.0:
            return 0.0

        mean_t = sum(p[0] for p in pts) / len(pts)
        mean_d = sum(p[1] for p in pts) / len(pts)
        denom = sum((p[0] - mean_t) ** 2 for p in pts)
        if denom <= 1e-6:
            return 0.0
        numer = sum((p[0] - mean_t) * (p[1] - mean_d) for p in pts)
        raw_slope = numer / denom

    capped = max(VELOCITY_CAP_MIN, min(VELOCITY_CAP_MAX, raw_slope))
    return round(capped, 4)


def get_thresholds(
    sensitivity: str = "balanced",
    fallback_gap_min: Optional[float] = None,
    has_fallback_checked: bool = False,
) -> Dict[str, float]:
    """
    Compute effective enter/exit probability thresholds combining:
      1. User sensitivity: 'balanced' (default) vs 'cautious'
      2. Consequence-aware fallback gap (Module D):
         - No backup train tonight (has_fallback_checked=True & fallback_gap_min is None): -0.05
         - Backup >= 180 min later: -0.04
         - Backup <= 20 min later:  +0.05
    """
    at_enter = DEFAULT_THRESHOLDS["at_risk_enter"]
    at_exit = DEFAULT_THRESHOLDS["at_risk_exit"]
    cr_enter = DEFAULT_THRESHOLDS["critical_enter"]
    cr_exit = DEFAULT_THRESHOLDS["critical_exit"]

    sens = str(sensitivity or "balanced").strip().lower()
    if sens == "cautious":
        at_enter -= 0.05
        at_exit -= 0.04
        cr_enter -= 0.07
        cr_exit -= 0.05

    gap_adj = 0.0
    if has_fallback_checked and fallback_gap_min is None:
        gap_adj = -0.05  # last train of the night — warn earlier
    elif fallback_gap_min is not None:
        if fallback_gap_min >= 180.0:
            gap_adj = -0.04
        elif fallback_gap_min <= 20.0:
            gap_adj = 0.05

    at_enter = max(0.20, min(0.50, at_enter + gap_adj))
    at_exit = max(0.10, min(at_enter - 0.10, at_exit + gap_adj * 0.6))
    cr_enter = max(at_enter + 0.18, min(0.85, cr_enter + gap_adj))
    cr_exit = max(at_exit + 0.15, min(cr_enter - 0.12, cr_exit + gap_adj * 0.6))

    return {
        "at_risk_enter": round(at_enter, 3),
        "at_risk_exit": round(at_exit, 3),
        "critical_enter": round(cr_enter, 3),
        "critical_exit": round(cr_exit, 3),
        "sensitivity": "cautious" if sens == "cautious" else "balanced",
        "consequence_adjustment": round(gap_adj, 3),
    }


def get_next_poll_interval_min(
    state: str,
    time_to_arr_min: float,
) -> Optional[int]:
    """
    Adaptive polling interval for Amazon EventBridge Scheduler one-time at() rules:
      - MISSED / COMPLETED -> None (stop polling cleanly)
      - <= 30 min to arrival OR AT_RISK / CRITICAL -> 2 min
      - <= 90 min to arrival -> 6 min (5–10 min band)
      - > 90 min to arrival  -> 20 min (20–30 min band)
    """
    st = str(state or "WATCHING").upper()
    if st in ("MISSED", "COMPLETED"):
        return None
    if time_to_arr_min <= 30.0 or st in ("AT_RISK", "CRITICAL"):
        return 2
    if time_to_arr_min <= 90.0:
        return 6
    return 20


# ---------------------------------------------------------------------------
# Clock formatting helper
# ---------------------------------------------------------------------------

def format_clock_min(minute_of_day: float) -> str:
    """Format minutes since midnight (may exceed 1440 for next day) as HH:MM."""
    total = int(round(minute_of_day))
    day_offset = total // 1440
    m = total % 1440
    hh = m // 60
    mm = m % 60
    if day_offset > 0:
        return f"{hh:02d}:{mm:02d}+{day_offset}"
    return f"{hh:02d}:{mm:02d}"


# ---------------------------------------------------------------------------
# 5 Deterministic Alert Templates (README Module E)
# ---------------------------------------------------------------------------

def render_alert_template(
    alert_type: str,
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """
    Render one of the 5 deterministic alert templates (zero LLM cost/hallucination):
      AT_RISK | CRITICAL | FEED_STALE | RECOVERED | MISSED
    """
    ctx = context or {}
    t1 = ctx.get("train1_no", "Train 1")
    t2 = ctx.get("train2_no", "Train 2")
    stn = ctx.get("station_code", "junction")
    p_pct = int(round(float(ctx.get("p_miss", 0.0)) * 100))
    margin = float(ctx.get("margin_min", 0.0))
    sigma = float(ctx.get("sigma_eff", 0.0))
    stale = int(round(float(ctx.get("stale_min", 0.0))))
    mu_buf = float(ctx.get("mu_buf_min", 0.0))
    from_pf = ctx.get("from_pf", "?")
    to_pf = ctx.get("to_pf", "?")
    top_fb = ctx.get("top_fallback")
    fb_line = ""
    if top_fb:
        fb_line = (
            f" Best backup: {top_fb.get('train_no')} "
            f"({top_fb.get('dep_time', '')}, +{int(round(float(top_fb.get('extra_wait_min', 0))))} min wait, "
            f"{int(round(float(top_fb.get('catch_prob', 0)) * 100))}% catch)."
        )

    margin_txt = f"{margin:+.0f} min margin"
    doubt_txt = f"±{sigma:.0f} min doubt"

    templates = {
        "AT_RISK": {
            "alert_type": "AT_RISK",
            "severity": "warning",
            "title": f"Fog Mode: Connection AT RISK at {stn} ({p_pct}% miss chance)",
            "body": (
                f"{t1} → {t2} at {stn} (PF {from_pf} → PF {to_pf}, {mu_buf:.0f} min transfer buffer). "
                f"Current cushion: {margin_txt}, {doubt_txt}. "
                f"Miss probability rose to {p_pct}%."
                + (f" GPS feed silent for {stale} min." if stale >= 10 else "")
                + fb_line
            ),
        },
        "CRITICAL": {
            "alert_type": "CRITICAL",
            "severity": "high",
            "title": f"Fog Mode: CRITICAL connection risk at {stn} ({p_pct}%)",
            "body": (
                f"High chance of missing {t2} from {t1} at {stn} (PF {from_pf} → PF {to_pf}). "
                f"Buffer {mu_buf:.0f} min leaves {margin_txt} ({doubt_txt}), P_miss={p_pct}%. "
                f"Move near exit doors and review backup options now."
                + fb_line
            ),
        },
        "FEED_STALE": {
            "alert_type": "FEED_STALE",
            "severity": "info",
            "title": f"Fog Mode: Signal silent for {stale} min ({t1} → {stn})",
            "body": (
                f"No confirmed GPS update for {t1} in {stale} min inside the final 90 min. "
                f"Uncertainty widened to {doubt_txt} ({margin_txt}, P_miss={p_pct}%). "
                f"We will keep checking every 2 min and only escalate if risk truly crosses threshold."
            ),
        },
        "RECOVERED": {
            "alert_type": "RECOVERED",
            "severity": "success",
            "title": f"Fog Mode: Connection RECOVERED at {stn} ({p_pct}% miss risk)",
            "body": (
                f"Good news: {t1} → {t2} at {stn} stabilized across 2 consecutive checks. "
                f"Current cushion is {margin_txt} ({doubt_txt}), miss risk down to {p_pct}%. "
                f"Back to normal WATCHING mode."
            ),
        },
        "MISSED": {
            "alert_type": "MISSED",
            "severity": "critical",
            "title": f"Fog Mode: Connection MISSED at {stn} ({t1} → {t2})",
            "body": (
                f"Confirmed: {t1} can no longer make {t2} at {stn} "
                f"with {mu_buf:.0f} min transfer buffer (final margin {margin_txt})."
                + (fb_line if fb_line else " No later direct fallback train found in tonight's window.")
            ),
        },
    }

    key = str(alert_type).upper()
    if key not in templates:
        raise ValueError(f"Unknown alert_type: {alert_type}")
    return templates[key]


# ---------------------------------------------------------------------------
# Single-Poll Evaluation (Fog Mode Hysteresis Engine)
# ---------------------------------------------------------------------------

def evaluate_poll(
    *,
    poll_index: int,
    now_min: float,
    sched_arr_1_min: float,
    sched_dep_2_min: float,
    mu_buf_min: float,
    sigma_buf_min: float,
    sigma_delay_min: float = 6.0,
    delay_min: Optional[float] = None,
    stale_min: Optional[float] = None,
    is_confirmed_ping: bool = True,
    prev_state: Optional[TripState] = None,
    sensitivity: str = "balanced",
    fallback_gap_min: Optional[float] = None,
    has_fallback_checked: bool = False,
    force_missed: bool = False,
    alert_context: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], TripState]:
    """
    Evaluate one polling tick with Fog Mode's full uncertainty + hysteresis engine.

    Returns (audit_event_dict, next_trip_state).
    audit_event_dict matches DynamoDB TripEvents schema and Replay Lab chart schema.
    """
    state = TripState.from_dict(prev_state.to_dict() if isinstance(prev_state, TripState) else prev_state)
    prev_alert_state = state.alert_state
    state.poll_count += 1

    # Handle confirmed vs silent / stale poll
    if is_confirmed_ping and delay_min is not None:
        effective_delay = float(delay_min)
        state.last_confirmed_delay_min = effective_delay
        state.last_confirmed_time_min = float(now_min)
        state.recent_pings.append([float(now_min), effective_delay])
        state.recent_pings = state.recent_pings[-3:]
        computed_stale = 0.0 if stale_min is None else max(0.0, float(stale_min))
    else:
        effective_delay = state.last_confirmed_delay_min if delay_min is None else float(delay_min)
        if stale_min is not None:
            computed_stale = max(0.0, float(stale_min))
        elif state.last_confirmed_time_min is not None:
            computed_stale = max(0.0, float(now_min) - state.last_confirmed_time_min)
        else:
            computed_stale = 0.0

    # Reset stale episode flag once fresh data resumes
    if computed_stale < 5.0 and is_confirmed_ping:
        state.stale_alert_sent = False

    # Velocity & ETA projection
    v_d = compute_delay_velocity(state.recent_pings)
    raw_eta_1 = sched_arr_1_min + effective_delay
    time_to_arr = raw_eta_1 - now_min
    time_to_dep = sched_dep_2_min - now_min
    horizon = min(max(time_to_arr, 0.0), VELOCITY_HORIZON_CAP_MIN)
    # Only extrapolate when we have a meaningful trend and time remaining
    projected_drift = 0.0
    if len(state.recent_pings) >= VELOCITY_MIN_PINGS and horizon > 2.0:
        projected_drift = max(-10.0, min(25.0, v_d * horizon * VELOCITY_DAMPING))

    mu_arr_1 = raw_eta_1 + projected_drift
    margin_min = sched_dep_2_min - mu_arr_1 - mu_buf_min

    # Uncertainty & P_miss
    sigmas = compute_sigma_eff(
        sigma_delay_min=sigma_delay_min,
        sigma_buf_min=sigma_buf_min,
        stale_min=computed_stale,
    )
    sigma_eff = sigmas["sigma_eff"]
    p_miss = compute_p_miss(margin_min, sigma_eff)

    # Thresholds (sensitivity + consequence-aware fallback gap)
    thresholds = get_thresholds(
        sensitivity=sensitivity,
        fallback_gap_min=fallback_gap_min,
        has_fallback_checked=has_fallback_checked,
    )

    # Terminal MISSED check
    auto_missed = (
        (now_min >= sched_dep_2_min - 1.0 and (mu_arr_1 + mu_buf_min) > sched_dep_2_min)
        or (time_to_dep <= 5.0 and margin_min <= -2.0)
        or (margin_min <= -8.0 and time_to_dep <= 20.0 and is_confirmed_ping)
    )
    is_missed = force_missed or (prev_alert_state == "MISSED") or auto_missed

    # Orthogonal FEED_STALE flag (inside final 90 min)
    feed_stale_active = (
        not is_missed
        and computed_stale >= STALE_ALERT_THRESHOLD_MIN
        and time_to_dep <= STALE_ALERT_WINDOW_MIN
    )
    state.feed_stale = feed_stale_active
    stale_alert_now = feed_stale_active and not state.stale_alert_sent

    # 4-State Hysteresis Transition Logic
    next_state = prev_alert_state
    decision = "NO_ACTION"
    alert_type: Optional[str] = None
    triggered_alerts: List[str] = []
    why_parts: List[str] = []

    if prev_alert_state == "MISSED":
        # Terminal — never spam again
        next_state = "MISSED"
        state.exit_streak = 0
        decision = "NO_ACTION"
        why_parts.append(
            f"Poll #{poll_index}: Trip is already MISSED (terminal). No further alerts sent."
        )
    elif is_missed:
        next_state = "MISSED"
        state.exit_streak = 0
        decision = "SENT"
        alert_type = "MISSED"
        triggered_alerts.append("MISSED")
        state.last_alert_time_min = float(now_min)
        state.last_alert_state = "MISSED"
        state.last_alert_p_miss = p_miss
        why_parts.append(
            f"Poll #{poll_index}: Connection MISSED (margin {margin_min:+.1f} min with {mu_buf_min:.1f} min buffer, "
            f"P_miss {p_miss * 100:.0f}%). Escalated to MISSED → Alert sent with fallback options."
        )
    else:
        # Compute candidate state & check escalation / de-escalation / cooldown
        escalated = False
        recovered_to_watching = False

        if prev_alert_state == "WATCHING":
            if p_miss >= thresholds["critical_enter"]:
                next_state = "CRITICAL"
                escalated = True
            elif p_miss >= thresholds["at_risk_enter"]:
                next_state = "AT_RISK"
                escalated = True
            state.exit_streak = 0

        elif prev_alert_state == "AT_RISK":
            if p_miss >= thresholds["critical_enter"]:
                next_state = "CRITICAL"
                state.exit_streak = 0
                escalated = True
            elif p_miss <= thresholds["at_risk_exit"]:
                state.exit_streak += 1
                if state.exit_streak >= HYSTERESIS_EXIT_STREAK_REQUIRED:
                    next_state = "WATCHING"
                    state.exit_streak = 0
                    recovered_to_watching = True
                else:
                    decision = "SUPPRESSED_HYSTERESIS"
                    why_parts.append(
                        f"Poll #{poll_index}: P_miss dipped to {p_miss * 100:.0f}% "
                        f"(≤ {thresholds['at_risk_exit'] * 100:.0f}% exit threshold), "
                        f"streak {state.exit_streak}/{HYSTERESIS_EXIT_STREAK_REQUIRED}. "
                        f"Holding AT_RISK → Suppressed by hysteresis."
                    )
            else:
                state.exit_streak = 0
                # Stayed inside AT_RISK band — check whether cooldown suppresses re-alert
                if p_miss >= thresholds["at_risk_enter"]:
                    time_since_alert = (
                        math.inf
                        if state.last_alert_time_min is None
                        else (float(now_min) - state.last_alert_time_min)
                    )
                    delta_p = (
                        0.0
                        if state.last_alert_p_miss is None
                        else (p_miss - state.last_alert_p_miss)
                    )
                    if delta_p >= DELTA_PMISS_BYPASS:
                        decision = "SENT"
                        alert_type = "AT_RISK"
                        triggered_alerts.append("AT_RISK")
                        state.last_alert_time_min = float(now_min)
                        state.last_alert_state = "AT_RISK"
                        state.last_alert_p_miss = p_miss
                        why_parts.append(
                            f"Poll #{poll_index}: P_miss jumped by +{delta_p * 100:.0f}% "
                            f"(to {p_miss * 100:.0f}%, ≥20% spike bypasses cooldown) → Alert sent."
                        )
                    elif time_since_alert < COOLDOWN_MIN:
                        decision = "SUPPRESSED_COOLDOWN"
                        why_parts.append(
                            f"Poll #{poll_index}: Still AT_RISK (P_miss {p_miss * 100:.0f}%, "
                            f"margin {margin_min:+.1f} min ± {sigma_eff:.1f} min doubt). "
                            f"Only {time_since_alert:.0f} min since last alert (<{COOLDOWN_MIN:.0f} min cooldown) "
                            f"→ Suppressed."
                        )
                    else:
                        decision = "NO_ACTION"
                        why_parts.append(
                            f"Poll #{poll_index}: Steady in AT_RISK (P_miss {p_miss * 100:.0f}%, "
                            f"margin {margin_min:+.1f} min ± {sigma_eff:.1f} min). No new transition → Quiet."
                        )
                else:
                    # Inside hysteresis deadband (exit < p_miss < enter)
                    decision = "SUPPRESSED_HYSTERESIS"
                    why_parts.append(
                        f"Poll #{poll_index}: P_miss {p_miss * 100:.0f}% sits inside hysteresis deadband "
                        f"({thresholds['at_risk_exit'] * 100:.0f}%–{thresholds['at_risk_enter'] * 100:.0f}%). "
                        f"Holding AT_RISK → Suppressed noisy flip."
                    )

        elif prev_alert_state == "CRITICAL":
            if p_miss <= thresholds["critical_exit"]:
                state.exit_streak += 1
                if state.exit_streak >= HYSTERESIS_EXIT_STREAK_REQUIRED:
                    if p_miss <= thresholds["at_risk_exit"]:
                        next_state = "WATCHING"
                        recovered_to_watching = True
                    else:
                        next_state = "AT_RISK"
                        decision = "NO_ACTION"
                        why_parts.append(
                            f"Poll #{poll_index}: Risk eased to {p_miss * 100:.0f}% for "
                            f"{HYSTERESIS_EXIT_STREAK_REQUIRED} consecutive polls. Stepped down CRITICAL → AT_RISK."
                        )
                    state.exit_streak = 0
                else:
                    decision = "SUPPRESSED_HYSTERESIS"
                    why_parts.append(
                        f"Poll #{poll_index}: P_miss eased to {p_miss * 100:.0f}% "
                        f"(≤ {thresholds['critical_exit'] * 100:.0f}% exit), "
                        f"streak {state.exit_streak}/{HYSTERESIS_EXIT_STREAK_REQUIRED}. "
                        f"Holding CRITICAL → Suppressed by hysteresis."
                    )
            else:
                state.exit_streak = 0
                time_since_alert = (
                    math.inf
                    if state.last_alert_time_min is None
                    else (float(now_min) - state.last_alert_time_min)
                )
                delta_p = 0.0 if state.last_alert_p_miss is None else (p_miss - state.last_alert_p_miss)
                if time_since_alert < COOLDOWN_MIN and delta_p < DELTA_PMISS_BYPASS:
                    decision = "SUPPRESSED_COOLDOWN"
                    why_parts.append(
                        f"Poll #{poll_index}: Still CRITICAL (P_miss {p_miss * 100:.0f}%). "
                        f"Last alert {time_since_alert:.0f} min ago (<{COOLDOWN_MIN:.0f} min cooldown) → Suppressed."
                    )
                else:
                    decision = "NO_ACTION"
                    why_parts.append(
                        f"Poll #{poll_index}: Remains CRITICAL (P_miss {p_miss * 100:.0f}%, "
                        f"margin {margin_min:+.1f} min ± {sigma_eff:.1f} min). Monitoring every 2 min."
                    )

        # Apply escalation / recovery alerts
        if escalated:
            decision = "SENT"
            alert_type = next_state
            triggered_alerts.append(next_state)
            state.last_alert_time_min = float(now_min)
            state.last_alert_state = next_state
            state.last_alert_p_miss = p_miss
            stale_note = f" after {computed_stale:.0f} min without a ping" if computed_stale >= 10 else ""
            why_parts.append(
                f"Poll #{poll_index}: P_miss hit {p_miss * 100:.0f}%{stale_note}. "
                f"Margin {margin_min:+.1f} min vs doubt ±{sigma_eff:.1f} min "
                f"({prev_alert_state} → {next_state}) → Alert sent."
            )
        elif recovered_to_watching:
            decision = "SENT"
            alert_type = "RECOVERED"
            triggered_alerts.append("RECOVERED")
            state.last_alert_time_min = float(now_min)
            state.last_alert_state = "WATCHING"
            state.last_alert_p_miss = p_miss
            why_parts.append(
                f"Poll #{poll_index}: P_miss stayed ≤ {thresholds['at_risk_exit'] * 100:.0f}% "
                f"for {HYSTERESIS_EXIT_STREAK_REQUIRED} consecutive polls "
                f"(now {p_miss * 100:.0f}%, margin {margin_min:+.1f} min ± {sigma_eff:.1f} min) "
                f"→ Single RECOVERED alert sent."
            )

        # Orthogonal FEED_STALE notification (once per dropout episode)
        if stale_alert_now:
            state.stale_alert_sent = True
            triggered_alerts.append("FEED_STALE")
            if alert_type is None:
                alert_type = "FEED_STALE"
                decision = "SENT"
                why_parts = [
                    f"Poll #{poll_index}: GPS feed silent for {computed_stale:.0f} min inside final 90 min. "
                    f"Doubt widened to ±{sigma_eff:.1f} min (P_miss {p_miss * 100:.0f}%, margin {margin_min:+.1f} min) "
                    f"→ Single FEED_STALE alert sent."
                ]
            else:
                why_parts.append(
                    f" Also flagged FEED_STALE ({computed_stale:.0f} min silent)."
                )

    state.alert_state = next_state

    # Default calm explanation when still WATCHING
    if not why_parts:
        why_parts.append(
            f"Poll #{poll_index}: Margin {margin_min:+.1f} min vs doubt ±{sigma_eff:.1f} min "
            f"(P_miss {p_miss * 100:.0f}% < {thresholds['at_risk_enter'] * 100:.0f}% threshold). "
            f"Staying {next_state} → Quiet."
        )

    # Render alert message payload if an alert fired
    alert_payload = None
    if alert_type is not None:
        merged_ctx = dict(alert_context or {})
        merged_ctx.update({
            "p_miss": p_miss,
            "margin_min": margin_min,
            "sigma_eff": sigma_eff,
            "stale_min": computed_stale,
            "mu_buf_min": mu_buf_min,
        })
        alert_payload = render_alert_template(alert_type, merged_ctx)

    next_poll_min = get_next_poll_interval_min(next_state, time_to_arr)

    audit_event: Dict[str, Any] = {
        "poll_index": int(poll_index),
        "time_min": round(float(now_min), 1),
        "clock_label": format_clock_min(now_min),
        "eta_1_min": round(mu_arr_1, 2),
        "eta_1_clock": format_clock_min(mu_arr_1),
        "eta_low_min": round(mu_arr_1 - sigma_eff, 2),
        "eta_high_min": round(mu_arr_1 + sigma_eff, 2),
        "sched_dep_2_min": round(float(sched_dep_2_min), 1),
        "cutoff_min": round(float(sched_dep_2_min) - float(mu_buf_min), 2),
        "delay_min": round(effective_delay, 2),
        "projected_drift_min": round(projected_drift, 2),
        "velocity_v_d": v_d,
        "stale_min": round(computed_stale, 1),
        "is_confirmed_ping": bool(is_confirmed_ping),
        "mu_buf_min": round(float(mu_buf_min), 2),
        "sigma_delay_min": sigmas["sigma_delay_min"],
        "sigma_buf_min": sigmas["sigma_buf_min"],
        "sigma_stale_min": sigmas["sigma_stale_min"],
        "sigma_eff": sigma_eff,
        "margin_min": round(margin_min, 2),
        "p_miss": p_miss,
        "state": next_state,
        "prev_state": prev_alert_state,
        "feed_stale": feed_stale_active,
        "decision": decision,
        "alert_sent": decision == "SENT",
        "alert_type": alert_type,
        "triggered_alerts": triggered_alerts,
        "alert_message": alert_payload,
        "why": " ".join(why_parts),
        "next_poll_min": next_poll_min,
        "thresholds": thresholds,
    }
    return audit_event, state


# ---------------------------------------------------------------------------
# Naive 10-Min Baseline Rule (for Replay Lab side-by-side proof)
# ---------------------------------------------------------------------------

def evaluate_naive_poll(
    *,
    poll_index: int,
    now_min: float,
    sched_arr_1_min: float,
    sched_dep_2_min: float,
    reported_delay_min: float,
    prev_naive_state: str = "OK",
    threshold_min: float = NAIVE_THRESHOLD_MIN,
) -> Tuple[Dict[str, Any], str]:
    """
    Baseline 'Naive 10-Min Rule':
      - No dynamic walk buffer, no uncertainty ribbon, no staleness tracking,
        no hysteresis, and no cooldown.
      - Alerts every time raw gap crosses the 10-min mark (or turns < 0 past departure).
    """
    raw_eta_1 = sched_arr_1_min + float(reported_delay_min)
    raw_margin = sched_dep_2_min - raw_eta_1

    if raw_margin < 0.0 and now_min >= sched_dep_2_min - 5.0:
        cur_state = "MISSED"
    elif raw_margin < threshold_min:
        cur_state = "AT_RISK"
    else:
        cur_state = "OK"

    alert_sent = False
    alert_type: Optional[str] = None
    why = f"Poll #{poll_index}: Raw gap {raw_margin:+.0f} min (threshold {threshold_min:.0f} min). No change."

    if cur_state != prev_naive_state:
        alert_sent = True
        if cur_state == "MISSED":
            alert_type = "MISSED"
            why = f"Poll #{poll_index}: Naive rule sees raw gap {raw_margin:+.0f} min → MISSED alert sent."
        elif cur_state == "AT_RISK":
            alert_type = "AT_RISK"
            why = f"Poll #{poll_index}: Naive rule sees raw gap {raw_margin:+.0f} min < {threshold_min:.0f} min → Alert sent."
        else:
            alert_type = "RECOVERED"
            why = f"Poll #{poll_index}: Naive rule flips back ({raw_margin:+.0f} min ≥ {threshold_min:.0f} min) → Contradicting RECOVERED alert!"

    return {
        "poll_index": int(poll_index),
        "time_min": round(float(now_min), 1),
        "clock_label": format_clock_min(now_min),
        "reported_delay_min": round(float(reported_delay_min), 1),
        "margin_min": round(raw_margin, 1),
        "alert_state": cur_state,
        "alert_sent": alert_sent,
        "alert_type": alert_type,
        "why": why,
    }, cur_state


# ---------------------------------------------------------------------------
# Replay Lab Runner (matches POST /replay/run API contract)
# ---------------------------------------------------------------------------

def load_scenarios(scenarios_dir: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
    """Load all scenario JSON files from data/scenarios/ keyed by scenario_id."""
    target = Path(scenarios_dir) if scenarios_dir else DEFAULT_DATA_DIR / "scenarios"
    scenarios: Dict[str, Dict[str, Any]] = {}
    if not target.exists():
        return scenarios
    for fp in sorted(target.glob("*.json")):
        with fp.open("r", encoding="utf-8") as fh:
            sc = json.load(fh)
        if "scenario_id" in sc:
            scenarios[sc["scenario_id"]] = sc
    return scenarios


def run_replay(
    scenario: Dict[str, Any],
    profile: Optional[str] = None,
    platform_override: Optional[Dict[str, str]] = None,
    familiar: Optional[bool] = None,
    sensitivity: Optional[str] = None,
    stations_data: Optional[Dict[str, Dict[str, Any]]] = None,
    trains_data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Run the exact decision_engine + station_graph across a fog scenario trace.
    Returns side-by-side naive_results[] and fog_mode_results[] plus summary counters.
    """
    station_code = scenario["station_code"]
    prof_id = normalize_profile(profile or scenario.get("default_profile", "solo"))
    is_familiar = scenario.get("default_familiar", True) if familiar is None else bool(familiar)
    sens = sensitivity or scenario.get("default_sensitivity", "balanced")
    fog_level = scenario.get("fog_level", "dense")
    hour_ist = scenario.get("hour_ist")

    from_pf = str(scenario.get("from_pf", "2"))
    to_pf = str(scenario.get("to_pf", "6"))
    if platform_override:
        if platform_override.get("from_pf") is not None:
            from_pf = str(platform_override["from_pf"])
        if platform_override.get("to_pf") is not None:
            to_pf = str(platform_override["to_pf"])

    if stations_data is None:
        stations_data = load_stations()

    walk_route = compute_route(
        station_code=station_code,
        from_pf=from_pf,
        to_pf=to_pf,
        profile=prof_id,
        stations_data=stations_data,
        familiar=is_familiar,
        fog_level=fog_level,
        hour_ist=hour_ist,
        from_position=(platform_override or {}).get("from_position", "middle"),
        to_position=(platform_override or {}).get("to_position", "middle"),
    )

    sched_arr_1 = float(scenario["sched_arr_1_min"])
    sched_dep_2 = float(scenario["sched_dep_2_min"])
    sigma_delay = float(scenario.get("sigma_delay_min", 5.0))
    fallback_gap_min = scenario.get("fallback_gap_min")
    has_fb_checked = "fallback_gap_min" in scenario

    # Optional fallback lookup for templates & final display
    fallbacks: List[Dict[str, Any]] = []
    if trains_data is not None and scenario.get("destination_code"):
        from core.fallbacks import find_and_rank_fallbacks

        fb_bundle = find_and_rank_fallbacks(
            transfer_station=station_code,
            leg1_mu_arr_min=sched_arr_1 + float(scenario.get("initial_delay_min", 0.0)),
            leg1_sigma_eff_min=sigma_delay,
            leg2_train_no=scenario.get("train2_no", ""),
            destination_code=scenario["destination_code"],
            trains_seed=trains_data,
            stations_data=stations_data,
            profile=prof_id,
            familiar=is_familiar,
            fog_level=fog_level,
            hour_ist=hour_ist,
            from_pf=from_pf,
            leg2_sched_dep_min=sched_dep_2,
        )
        fallbacks = fb_bundle["fallbacks"]
        if not has_fb_checked:
            fallback_gap_min = fb_bundle["fallback_gap_min"]
            has_fb_checked = True

    top_fb = fallbacks[0] if fallbacks else None

    naive_results: List[Dict[str, Any]] = []
    fog_results: List[Dict[str, Any]] = []

    naive_state = "OK"
    trip_state = TripState(
        alert_state="WATCHING",
        last_confirmed_delay_min=float(scenario.get("initial_delay_min", 0.0)),
    )
    last_reported_delay = float(scenario.get("initial_delay_min", 0.0))

    alert_context = {
        "train1_no": scenario.get("train1_no", "Train 1"),
        "train2_no": scenario.get("train2_no", "Train 2"),
        "station_code": station_code,
        "from_pf": from_pf,
        "to_pf": to_pf,
        "top_fallback": top_fb,
    }

    for idx, ping in enumerate(scenario.get("pings", []), start=1):
        now_min = float(ping["time_min"])
        is_confirmed = bool(ping.get("is_confirmed_ping", True))
        stale_val = ping.get("stale_min")
        delay_val = ping.get("delay_min")
        if delay_val is not None:
            last_reported_delay = float(delay_val)

        # Allow mid-scenario platform switch in a ping (optional dynamic demo)
        ping_from_pf = str(ping.get("from_pf", from_pf))
        ping_to_pf = str(ping.get("to_pf", to_pf))
        if (ping_from_pf != walk_route["from_pf"] or ping_to_pf != walk_route["to_pf"]) and not platform_override:
            walk_route = compute_route(
                station_code=station_code,
                from_pf=ping_from_pf,
                to_pf=ping_to_pf,
                profile=prof_id,
                stations_data=stations_data,
                familiar=is_familiar,
                fog_level=fog_level,
                hour_ist=hour_ist,
                from_position=(platform_override or {}).get("from_position", "middle"),
                to_position=(platform_override or {}).get("to_position", "middle"),
            )
            alert_context["from_pf"] = ping_from_pf
            alert_context["to_pf"] = ping_to_pf

        n_event, naive_state = evaluate_naive_poll(
            poll_index=idx,
            now_min=now_min,
            sched_arr_1_min=sched_arr_1,
            sched_dep_2_min=sched_dep_2,
            reported_delay_min=last_reported_delay,
            prev_naive_state=naive_state,
        )
        naive_results.append(n_event)

        f_event, trip_state = evaluate_poll(
            poll_index=idx,
            now_min=now_min,
            sched_arr_1_min=sched_arr_1,
            sched_dep_2_min=sched_dep_2,
            mu_buf_min=walk_route["mu_buf_min"],
            sigma_buf_min=walk_route["sigma_buf_min"],
            sigma_delay_min=sigma_delay,
            delay_min=delay_val,
            stale_min=stale_val,
            is_confirmed_ping=is_confirmed,
            prev_state=trip_state,
            sensitivity=sens,
            fallback_gap_min=fallback_gap_min,
            has_fallback_checked=has_fb_checked,
            force_missed=bool(ping.get("force_missed", False)),
            alert_context=alert_context,
        )
        fog_results.append(f_event)

    # Recompute fallbacks using the final ETA & uncertainty if trains_data supplied
    if trains_data is not None and scenario.get("destination_code") and fog_results:
        from core.fallbacks import find_and_rank_fallbacks

        last_f = fog_results[-1]
        fb_bundle = find_and_rank_fallbacks(
            transfer_station=station_code,
            leg1_mu_arr_min=last_f["eta_1_min"],
            leg1_sigma_eff_min=last_f["sigma_eff"],
            leg2_train_no=scenario.get("train2_no", ""),
            destination_code=scenario["destination_code"],
            trains_seed=trains_data,
            stations_data=stations_data,
            profile=prof_id,
            familiar=is_familiar,
            fog_level=fog_level,
            hour_ist=hour_ist,
            from_pf=walk_route["from_pf"],
            leg2_sched_dep_min=sched_dep_2,
        )
        fallbacks = fb_bundle["fallbacks"]

    naive_alerts_sent = sum(1 for r in naive_results if r["alert_sent"])
    # Contradicting alert = any flip AFTER the initial alert (e.g., AT_RISK -> RECOVERED -> AT_RISK)
    sent_naive = [r for r in naive_results if r["alert_sent"]]
    naive_contradictions = max(0, len(sent_naive) - 1)
    fog_alerts_sent = sum(1 for r in fog_results if r["alert_sent"])
    fog_hyst_supp = sum(1 for r in fog_results if r["decision"] == "SUPPRESSED_HYSTERESIS")
    fog_cool_supp = sum(1 for r in fog_results if r["decision"] == "SUPPRESSED_COOLDOWN")
    fog_suppressed = fog_hyst_supp + fog_cool_supp

    return {
        "scenario_id": scenario["scenario_id"],
        "title": scenario.get("title", scenario["scenario_id"]),
        "subtitle": scenario.get("subtitle", ""),
        "description": scenario.get("description", ""),
        "station_code": station_code,
        "train1_no": scenario.get("train1_no"),
        "train1_name": scenario.get("train1_name"),
        "train2_no": scenario.get("train2_no"),
        "train2_name": scenario.get("train2_name"),
        "from_pf": walk_route["from_pf"],
        "to_pf": walk_route["to_pf"],
        "profile": prof_id,
        "familiar": is_familiar,
        "sensitivity": sens,
        "fog_level": fog_level,
        "walk_route": walk_route,
        "summary": {
            "naive_alerts_sent": naive_alerts_sent,
            "naive_contradictions": naive_contradictions,
            "fog_mode_alerts_sent": fog_alerts_sent,
            "fog_mode_suppressed": fog_suppressed,
            "fog_mode_hysteresis_suppressed": fog_hyst_supp,
            "fog_mode_cooldown_suppressed": fog_cool_supp,
            "alerts_saved": max(0, naive_alerts_sent - fog_alerts_sent),
            "final_state": fog_results[-1]["state"] if fog_results else "WATCHING",
            "feed_stale_triggered": any(r["feed_stale"] for r in fog_results),
            "total_polls": len(fog_results),
        },
        "naive_results": naive_results,
        "fog_mode_results": fog_results,
        "fallbacks": fallbacks,
    }
