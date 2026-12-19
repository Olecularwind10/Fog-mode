"""Dual-mode RailRadar adapter with DynamoDB cache fallback."""

import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


def _get_cached(table, cache_key):
    if table is None:
        return None
    try:
        response = table.get_item(Key={"cache_key": cache_key})
        item = response.get("Item")
        if item is not None:
            ttl = item.get("ttl")
            if ttl is not None:
                import time
                if int(ttl) <= int(time.time()):
                    return None
        return item
    except Exception:
        return None


def _put_cached(table, cache_key, payload, ttl):
    if table is None:
        return
    try:
        item = dict(payload)
        item["cache_key"] = cache_key
        item["ttl"] = int(ttl)
        table.put_item(Item=item)
    except Exception:
        return


def fetch_leg1_ping(trip, trains_cache_table=None, mode="sim", scenario_data=None, tick_index=0, now_epoch=None):
    trip = dict(trip or {})
    if mode == "live":
        import time
        train_no = str(trip.get("leg1_train", trip.get("train_no", "")))
        journey_date = str(trip.get("journey_date", ""))
        cache_key = f"LIVE#{train_no}#{journey_date}"
        now = int(now_epoch if now_epoch is not None else time.time())
        cached = _get_cached(trains_cache_table, cache_key)
        if cached:
            ping = dict(cached)
            ping.pop("ttl", None)
            ping.pop("cache_key", None)
            ping["source"] = "live_cache"
            return ping

        api_key = env_value("RAILRADAR_API_KEY")
        url = f"https://api.railradar.in/v1/trains/{train_no}/live"
        request = Request(url, headers={"Authorization": f"Bearer {api_key}"})
        try:
            with urlopen(request, timeout=6) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError):
            ping = dict(cached) if cached else None
            if ping:
                ping.pop("ttl", None)
                ping.pop("cache_key", None)
                ping["feed_status"] = "stale"
                ping["source"] = "live_cache"
                return ping
            return {
                "observed_at_epoch": float(now),
                "last_confirmed_epoch": float(now - 40 * 60),
                "delay_min": 0.0,
                "platform": trip.get("from_pf"),
                "feed_status": "stale",
                "actual_arr_epoch": None,
                "source": "fallback",
            }

        ping = {
            "observed_at_epoch": float(data.get("observed_at_epoch", data.get("timestamp_epoch", now))),
            "last_confirmed_epoch": float(data.get("last_confirmed_epoch", data.get("observed_at_epoch", now))),
            "delay_min": float(data.get("delay_min", data.get("delay", 0))),
            "platform": str(data.get("platform", trip.get("from_pf", ""))),
            "feed_status": str(data.get("feed_status", "live")),
            "actual_arr_epoch": data.get("actual_arr_epoch"),
            "source": "live",
        }
        _put_cached(trains_cache_table, cache_key, ping, now + 180)
        return ping

    if scenario_data is None:
        from seed_data import get_scenario
        scenario_data = get_scenario(trip.get("scenario_id"))
    ticks = scenario_data.get("ticks", []) if isinstance(scenario_data, dict) else []
    if not ticks:
        return {
            "observed_at_epoch": float(now_epoch if now_epoch is not None else 0),
            "last_confirmed_epoch": float(now_epoch if now_epoch is not None else 0),
            "delay_min": 0.0,
            "platform": trip.get("from_pf"),
            "feed_status": "live",
            "actual_arr_epoch": None,
            "source": "sim",
        }
    index = max(0, min(int(tick_index), len(ticks) - 1))
    return dict(ticks[index])


def env_value(name):
    return os.getenv(name, "")


def fetch_live_between(from_code, to_code, trains_cache_table=None, now_epoch=None):
    import time
    now = int(now_epoch if now_epoch is not None else time.time())
    cache_key = f"BETWEEN#{str(from_code).upper()}#{str(to_code).upper()}"
    cached = _get_cached(trains_cache_table, cache_key)
    if cached:
        return list(cached.get("payload", []))

    api_key = env_value("RAILRADAR_API_KEY")
    url = f"https://api.railradar.in/v1/trains/between/{from_code}/{to_code}"
    request = Request(url, headers={"Authorization": f"Bearer {api_key}"})
    try:
        with urlopen(request, timeout=6) as response:
            data = json.loads(response.read().decode("utf-8"))
        payload = data if isinstance(data, list) else data.get("trains", [])
        if not isinstance(payload, list):
            payload = []
        _put_cached(trains_cache_table, cache_key, {"payload": payload}, now + 300)
        return payload
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError):
        return []
