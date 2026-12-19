"""Fog Mode pure-Python core package (zero boto3 / zero external dependencies)."""

from core.station_graph import (
    PROFILES,
    FOG_MULTIPLIERS,
    compute_route,
    compute_transfer_buffer,
    get_crowd_multiplier,
    normalize_profile,
    load_stations,
)
from core.decision_engine import (
    ALERT_STATES,
    DECISIONS,
    ALERT_TYPES,
    DEFAULT_THRESHOLDS,
    TripState,
    normal_cdf,
    compute_p_miss,
    compute_delay_velocity,
    compute_sigma_eff,
    get_thresholds,
    get_next_poll_interval_min,
    render_alert_template,
    evaluate_poll,
    evaluate_naive_poll,
    run_replay,
)
from core.fallbacks import (
    find_and_rank_fallbacks,
    summarize_fallback_gap,
)

__all__ = [
    "PROFILES",
    "FOG_MULTIPLIERS",
    "compute_route",
    "compute_transfer_buffer",
    "get_crowd_multiplier",
    "normalize_profile",
    "load_stations",
    "ALERT_STATES",
    "DECISIONS",
    "ALERT_TYPES",
    "DEFAULT_THRESHOLDS",
    "TripState",
    "normal_cdf",
    "compute_p_miss",
    "compute_delay_velocity",
    "compute_sigma_eff",
    "get_thresholds",
    "get_next_poll_interval_min",
    "render_alert_template",
    "evaluate_poll",
    "evaluate_naive_poll",
    "run_replay",
    "find_and_rank_fallbacks",
    "summarize_fallback_gap",
]
