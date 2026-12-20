"""Shared HTTP contract adapters for Lambda handlers."""
import json
from functools import lru_cache
from pathlib import Path

try:
    from p1.core.station_graph import compute_route, load_stations
    from p1.core.fallbacks import load_trains_seed
except ImportError:
    from .p1.core.station_graph import compute_route, load_stations
    from .p1.core.fallbacks import load_trains_seed

DATA = Path(__file__).resolve().parent / "p1" / "data"
PROFILES = ("solo", "heavy_luggage", "senior", "lift_only")
SCENARIOS = ("dense_fog_dropout", "noisy_flapping", "false_alarm_recovery", "confirmed_miss")


@lru_cache(maxsize=1)
def stations():
    return load_stations()


@lru_cache(maxsize=1)
def trains():
    return load_trains_seed()


@lru_cache(maxsize=4)
def scenario(scenario_id):
    if scenario_id not in SCENARIOS:
        return None
    return json.loads((DATA / "scenarios" / (scenario_id + ".json")).read_text(encoding="utf-8"))


def station_route(code, from_pf, to_pf, profile="solo", familiar=True,
                  from_position="middle", to_position="middle"):
    route = compute_route(code, from_pf, to_pf, profile=profile, stations_data=stations(),
                          familiar=familiar, from_position=from_position, to_position=to_position)
    route.update(from_position=from_position, to_position=to_position)
    # The polling engine also consumes this lower walking bound.
    route.setdefault("min_walk_min", max(1.0, route["mu_buf_min"] - route["sigma_buf_min"]))
    return route


def simulation_ticks(scenario_id, scheduled_arr_epoch, from_pf):
    """Translate a P1 demo trace onto a registered trip's time axis."""
    trace = scenario(scenario_id)
    if not trace:
        return None
    base = float(trace["sched_arr_1_min"])
    ticks = []
    for ping in trace["pings"]:
        observed = float(scheduled_arr_epoch) + (float(ping["time_min"]) - base) * 60
        ticks.append({
            "observed_at_epoch": observed,
            "last_confirmed_epoch": observed - float(ping.get("stale_min", 0)) * 60,
            "delay_min": float(ping.get("delay_min", 0)),
            "platform": str(ping.get("from_pf", from_pf)),
            "feed_status": "live" if ping.get("is_confirmed_ping", True) else "stale",
            "source": "simulation",
        })
    return ticks
