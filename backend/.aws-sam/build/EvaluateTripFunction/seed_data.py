"""Compact synthetic seed fixtures for Fog Mode development and replay demos."""

from datetime import datetime, timedelta, timezone


IST = timezone(timedelta(hours=5, minutes=30))


def resolve_ist_epoch(journey_date, hhmm, day_offset=0):
    """Resolve an IST journey time to a UTC epoch timestamp."""
    hour, minute = (int(hhmm[:2]), int(hhmm[2:]))
    extra_day = 0
    if hour == 24:
        hour = 0
        extra_day = 1
    date = datetime.strptime(str(journey_date), "%Y-%m-%d").date()
    local = datetime(date.year, date.month, date.day, hour, minute, tzinfo=IST)
    local += timedelta(days=int(day_offset) + extra_day)
    return local.astimezone(timezone.utc).timestamp()


def _graph(code):
    return {
        "synthetic_sample_for_dev": True,
        "station_code": code,
        "is_illustrative": True,
        "layout_note": "Illustrative schematic layout (not official station blueprint)",
        "nodes": [
            {"id": "PF2", "label": "Platform 2", "platform": "2", "type": "platform", "x": 0, "y": 20},
            {"id": "PF3", "label": "Platform 3", "platform": "3", "type": "platform", "x": 35, "y": 20},
            {"id": "PF6", "label": "Platform 6", "platform": "6", "type": "platform", "x": 70, "y": 20},
            {"id": "STAIRS", "label": "Foot overbridge stairs", "type": "stairs", "x": 35, "y": 45},
            {"id": "LIFT", "label": "Lift", "type": "lift", "x": 35, "y": 65},
        ],
        "edges": [
            {"from": "PF2", "to": "STAIRS", "walk_min": 1.2, "step_free": False, "crowd_factor": 1.0, "kind": "stairs", "direction_hint": "Use the staircase marked PF2"},
            {"from": "STAIRS", "to": "PF3", "walk_min": 1.0, "step_free": False, "crowd_factor": 1.0, "kind": "stairs", "direction_hint": "Descend toward PF3"},
            {"from": "STAIRS", "to": "PF6", "walk_min": 2.0, "step_free": False, "crowd_factor": 1.0, "kind": "stairs", "direction_hint": "Descend toward PF6"},
            {"from": "PF2", "to": "PF3", "walk_min": 2.2, "step_free": False, "crowd_factor": 1.0, "kind": "stairs", "direction_hint": "Cross the FOB stairs"},
            {"from": "PF2", "to": "PF6", "walk_min": 3.5, "step_free": False, "crowd_factor": 1.0, "kind": "stairs", "direction_hint": "Cross the FOB stairs"},
            {"from": "PF2", "to": "LIFT", "walk_min": 2.0, "step_free": True, "crowd_factor": 1.1, "kind": "lift", "direction_hint": "Take the lift toward the transfer bridge"},
            {"from": "LIFT", "to": "PF3", "walk_min": 2.2, "step_free": True, "crowd_factor": 1.1, "kind": "lift", "direction_hint": "Exit lift and follow PF3 signage"},
            {"from": "LIFT", "to": "PF6", "walk_min": 3.0, "step_free": True, "crowd_factor": 1.1, "kind": "lift", "direction_hint": "Exit lift and follow PF6 signage"},
        ],
    }


STATION_GRAPHS = {"CNB": _graph("CNB"), "NDLS": _graph("NDLS"), "AGC": _graph("AGC")}


def _train(train_no, name, origin, destination, stops):
    return {
        "synthetic_sample_for_dev": True,
        "train_no": train_no,
        "train_name": name,
        "origin": origin,
        "destination": destination,
        "stops": stops,
    }


def _stop(code, arr, dep, platform, mean=4.0, std=3.0, day=0):
    return {
        "station_code": code,
        "arr_hhmm": arr,
        "dep_hhmm": dep,
        "day_offset": day,
        "platform": platform,
        "mean_delay_min": mean,
        "std_delay_min": std,
    }


TRAINS_SEED = [
    _train("12001", "Kanpur Shatabdi", "NDLS", "CNB", [_stop("NDLS", "0600", "0610", "2"), _stop("CNB", "0910", "0920", "2")]),
    _train("22409", "Vande Bharat", "CNB", "NDLS", [_stop("CNB", "0925", "0935", "6"), _stop("NDLS", "1200", "1205", "3")]),
    _train("12302", "Poorva Express", "HWH", "NDLS", [_stop("CNB", "1020", "1030", "3"), _stop("NDLS", "1400", "1410", "6")]),
    _train("12562", "Swatantra Senani", "JAT", "NJP", [_stop("CNB", "1130", "1140", "6"), _stop("NDLS", "1500", "1510", "2")]),
    _train("14205", "Prayagraj Express", "LJN", "JAT", [_stop("CNB", "1300", "1310", "2"), _stop("AGC", "1550", "1600", "3")]),
    _train("12002", "Shatabdi Express", "CNB", "NDLS", [_stop("CNB", "1350", "1400", "3"), _stop("NDLS", "1630", "1640", "6")]),
    _train("12279", "Taj Express", "HWH", "GWL", [_stop("AGC", "1710", "1720", "2"), _stop("GWL", "2110", "2120", "3")]),
    _train("12617", "Mangala Express", "ERS", "NDLS", [_stop("AGC", "1810", "1820", "6"), _stop("NDLS", "2130", "2140", "2")]),
    _train("12875", "Puri Express", "PURI", "NDLS", [_stop("AGC", "1940", "1950", "3"), _stop("NDLS", "2300", "2310", "6")]),
    _train("04022", "Special Night 1", "CNB", "GWL", [_stop("CNB", "2050", "2100", "6"), _stop("AGC", "0000", "0010", "2", 7.0, 5.0, 1)]),
    _train("04024", "Special Night 2", "CNB", "NDLS", [_stop("CNB", "2250", "2300", "2"), _stop("NDLS", "0200", "0210", "6", 9.0, 6.0, 1)]),
    _train("22691", "Rajdhani Express", "RAJ", "NDLS", [_stop("AGC", "2350", "2400", "6"), _stop("NDLS", "0310", "0320", "3", 8.0, 5.0, 1)]),
    _train("12192", "Superfast Fallback", "JBP", "NDLS", [_stop("CNB", "1510", "1520", "3"), _stop("NDLS", "1810", "1820", "6")]),
]


PRESETS = [
    {"preset_id": "tight_cnb", "title": "Tight connection at Kanpur", "station_code": "CNB", "leg1_train": "12001", "leg2_train": "22409", "from_pf": "2", "to_pf": "6", "profile": "solo", "journey_date": "2026-12-20"},
    {"preset_id": "lift_ndls", "title": "Lift-only transfer at New Delhi", "station_code": "NDLS", "leg1_train": "12302", "leg2_train": "12562", "from_pf": "2", "to_pf": "6", "profile": "lift_only", "journey_date": "2026-12-20"},
    {"preset_id": "long_wait_agc", "title": "Long-wait night fallback at Agra", "station_code": "AGC", "leg1_train": "12279", "leg2_train": "12617", "from_pf": "3", "to_pf": "6", "profile": "senior", "journey_date": "2026-12-20"},
    {"preset_id": "platform_change_cnb", "title": "Platform change demo at Kanpur", "station_code": "CNB", "leg1_train": "12001", "leg2_train": "22409", "from_pf": "2", "to_pf": "6", "profile": "heavy_luggage", "journey_date": "2026-12-20"},
]


def _scenario(scenario_id, title, description, station, leg1, leg2, scheduled, departure, ticks, sigma=4.0, candidates=None):
    return {
        "synthetic_sample_for_dev": True,
        "scenario_id": scenario_id,
        "title": title,
        "description": description,
        "transfer_station": station,
        "leg1_train": leg1,
        "leg2_train": leg2,
        "from_pf": "2",
        "to_pf": "6",
        "scheduled_arr_epoch": float(scheduled),
        "leg2_dep_epoch": float(departure),
        "route_sigma_delay_min": sigma,
        "fallback_candidates": candidates or [],
        "ticks": ticks,
    }


_BASE = resolve_ist_epoch("2026-12-20", "1800")
_DEP = resolve_ist_epoch("2026-12-20", "1840")
_fallback = [
    {"train_no": "12192", "train_name": "Superfast Fallback", "dep_epoch": _DEP + 60 * 60, "platform": "3"},
    {"train_no": "04024", "train_name": "Special Night 2", "dep_epoch": _DEP + 3 * 60 * 60, "platform": "6"},
]


SCENARIOS = {
    "fog_dropout": _scenario(
        "fog_dropout", "Dense Fog + 30-Min Signal Dropout",
        "Delay grows gently while confirmed updates stop inside the final 90 minutes.",
        "CNB", "12001", "22409", _BASE, _DEP,
        [
            {"observed_at_epoch": _BASE - 100 * 60, "last_confirmed_epoch": _BASE - 100 * 60, "delay_min": 2, "platform": "2", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 90 * 60, "last_confirmed_epoch": _BASE - 90 * 60, "delay_min": 4, "platform": "2", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 80 * 60, "last_confirmed_epoch": _BASE - 80 * 60, "delay_min": 6, "platform": "2", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 70 * 60, "last_confirmed_epoch": _BASE - 70 * 60, "delay_min": 8, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 60 * 60, "last_confirmed_epoch": _BASE - 70 * 60, "delay_min": 10, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 50 * 60, "last_confirmed_epoch": _BASE - 70 * 60, "delay_min": 12, "platform": "6", "feed_status": "stale", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 40 * 60, "last_confirmed_epoch": _BASE - 70 * 60, "delay_min": 14, "platform": "6", "feed_status": "stale", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 30 * 60, "last_confirmed_epoch": _BASE - 70 * 60, "delay_min": 15, "platform": "6", "feed_status": "stale", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 20 * 60, "last_confirmed_epoch": _BASE - 20 * 60, "delay_min": 10, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
        ],
        candidates=_fallback,
    ),
    "noisy_flapping": _scenario(
        "noisy_flapping", "Noisy Flapping Signal",
        "Alternating delay values around the 10-minute cutoff.",
        "NDLS", "12302", "12562", _BASE, _DEP,
        [
            {"observed_at_epoch": _BASE + i * 180, "last_confirmed_epoch": _BASE + i * 180, "delay_min": 40 if i % 2 == 0 else 28, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"}
            for i in range(12)
        ],
        candidates=_fallback,
    ),
    "false_alarm_recovery": _scenario(
        "false_alarm_recovery", "False Alarm Recovery",
        "A brief delay spike is followed by two in-time polls.",
        "AGC", "14205", "12279", _BASE, _DEP,
        [
            {"observed_at_epoch": _BASE - 20 * 60, "last_confirmed_epoch": _BASE - 20 * 60, "delay_min": 26, "platform": "2", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 17 * 60, "last_confirmed_epoch": _BASE - 17 * 60, "delay_min": 28, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 14 * 60, "last_confirmed_epoch": _BASE - 14 * 60, "delay_min": 2, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 11 * 60, "last_confirmed_epoch": _BASE - 11 * 60, "delay_min": -2, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 8 * 60, "last_confirmed_epoch": _BASE - 8 * 60, "delay_min": -4, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
        ],
        candidates=_fallback,
    ),
    "confirmed_miss": _scenario(
        "confirmed_miss", "Confirmed Miss",
        "The arrival becomes confirmed after the final transfer cutoff.",
        "CNB", "04022", "22409", _BASE, _DEP,
        [
            {"observed_at_epoch": _BASE - 30 * 60, "last_confirmed_epoch": _BASE - 30 * 60, "delay_min": 8, "platform": "2", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 20 * 60, "last_confirmed_epoch": _BASE - 20 * 60, "delay_min": 14, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _BASE - 10 * 60, "last_confirmed_epoch": _BASE - 10 * 60, "delay_min": 20, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _DEP - 5 * 60, "last_confirmed_epoch": _DEP - 5 * 60, "delay_min": 25, "platform": "6", "feed_status": "live", "actual_arr_epoch": None, "source": "sim"},
            {"observed_at_epoch": _DEP + 5 * 60, "last_confirmed_epoch": _DEP + 5 * 60, "delay_min": 30, "platform": "6", "feed_status": "confirmed_arrived", "actual_arr_epoch": _DEP + 20 * 60, "source": "sim"},
        ],
        candidates=_fallback,
    ),
}


def get_station_graph(code):
    return STATION_GRAPHS.get(str(code).upper())


def get_scenario(scenario_id):
    return SCENARIOS.get(str(scenario_id))


def list_stations_summary():
    return [
        {"station_code": code, "is_illustrative": graph["is_illustrative"], "layout_note": graph["layout_note"]}
        for code, graph in sorted(STATION_GRAPHS.items())
    ]


def list_scenarios_summary():
    return [
        {"scenario_id": key, "title": value["title"], "description": value["description"], "transfer_station": value["transfer_station"]}
        for key, value in sorted(SCENARIOS.items())
    ]


def find_candidate_fallbacks(station_code, after_epoch, journey_date, dest=None):
    code = str(station_code).upper()
    cutoff = float(after_epoch)
    destination = str(dest).upper() if dest is not None else None
    candidates = []
    journey_day = str(journey_date)
    for train in TRAINS_SEED:
        if destination and str(train["destination"]).upper() != destination:
            continue
        for stop in train["stops"]:
            if str(stop["station_code"]).upper() != code:
                continue
            departure = resolve_ist_epoch(
                journey_day,
                stop["dep_hhmm"],
                stop["day_offset"],
            )
            if departure >= cutoff:
                candidates.append({
                    "train_no": train["train_no"],
                    "train_name": train["train_name"],
                    "dep_epoch": departure,
                    "platform": stop["platform"],
                    "mean_delay_min": stop["mean_delay_min"],
                    "std_delay_min": stop["std_delay_min"],
                    "synthetic_sample_for_dev": True,
                })
    candidates.sort(key=lambda item: (item["dep_epoch"], item["train_no"]))
    return candidates
