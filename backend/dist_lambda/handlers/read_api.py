import json

try:
    import engine
    import seed_data
    from contracts import station_route, PROFILES
    from aws_helpers import env, from_dynamo, get_table, json_response
    from adapters import railradar
except ImportError:
    from .. import engine, seed_data
    from ..contracts import station_route, PROFILES
    from ..aws_helpers import env, from_dynamo, get_table, json_response
    from ..adapters import railradar


def _query(event):
    return event.get("queryStringParameters") or {}


def _path(event):
    http = event.get("requestContext", {}).get("http", {})
    raw = http.get("path") or event.get("rawPath") or ""
    if raw:
        parts = [p for p in raw.split("/") if p]
        if len(parts) >= 2 and parts[0] not in ("trips", "stations", "fallbacks", "scenarios"):
            parts = parts[1:]
        raw = "/" + "/".join(parts)
    return raw


def _graph(station_code):
    try:
        table = get_table("STATION_GRAPHS_TABLE")
        item = table.get_item(Key={"station_code": station_code}).get("Item")
        if item:
            return from_dynamo(item)
    except Exception:
        pass
    return seed_data.get_station_graph(station_code)


def _bool(value, default=True):
    if value is None:
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def lambda_handler(event, context):
    method = event.get("requestContext", {}).get("http", {}).get("method")
    if method == "OPTIONS":
        return json_response(200, {})
    path = _path(event)
    params = event.get("pathParameters") or {}
    query = _query(event)

    if path.startswith("/trips/") and params.get("trip_id"):
        trip_id = params["trip_id"]
    else:
        trip_id = None
    if path.startswith("/trips/") and trip_id:
        trips = get_table("TRIPS_TABLE")
        raw = trips.get_item(Key={"trip_id": trip_id}).get("Item")
        if not raw:
            return json_response(404, {"error": "Trip not found"})
        trip = from_dynamo(raw)
        events_table = get_table("TRIP_EVENTS_TABLE")
        response = events_table.query(
            KeyConditionExpression="#trip = :trip",
            ExpressionAttributeNames={"#trip": "trip_id"},
            ExpressionAttributeValues={":trip": trip_id},
            ScanIndexForward=True,
        )
        events = [from_dynamo(item) for item in response.get("Items", [])]
        return json_response(200, {**trip, "events": events, "event_count": len(events)})

    if path.startswith("/stations/") and path.endswith("/map"):
        code = params.get("station_code") or path.split("/")[2]
        code = str(code).upper()
        profile = query.get("profile", "solo")
        positions = [query.get("from_position", "middle"), query.get("to_position", "middle")]
        if profile not in PROFILES or any(p not in ("front", "middle", "rear") for p in positions):
            return json_response(400, {"error": "Invalid profile or coach position"})
        route = station_route(code, query.get("from_pf", "2"), query.get("to_pf", "6"),
                              profile=profile, familiar=_bool(query.get("familiar"), True),
                              from_position=positions[0], to_position=positions[1])
        return json_response(200, route)

    if path == "/stations":
        return json_response(200, {
            "stations": seed_data.list_stations_summary(),
            "presets": seed_data.PRESETS,
            "synthetic_sample_for_dev": True,
        })

    if path == "/scenarios":
        return json_response(200, {
            "scenarios": seed_data.list_scenarios_summary(),
            "synthetic_sample_for_dev": True,
        })

    if path == "/fallbacks":
        station = query.get("station")
        if not station:
            return json_response(400, {"error": "station is required"})
        station = str(station).upper()
        journey_date = query.get("journey_date")
        after_epoch = query.get("after_epoch")
        try:
            after = float(after_epoch) if after_epoch is not None else 0.0
        except (TypeError, ValueError):
            return json_response(400, {"error": "after_epoch must be numeric"})
        dest = query.get("dest")
        candidates = seed_data.find_candidate_fallbacks(
            station, after, journey_date or "2026-12-20", dest=dest,
        )
        mode = query.get("mode")
        if mode == "live" and dest:
            candidates.extend(railradar.fetch_live_between(station, dest))
        graph = _graph(station)
        ranked = engine.rank_fallbacks(
            after,
            0.0,
            candidates,
            transfer_profile=query.get("profile", "solo"),
            station_graph=graph,
            from_pf=query.get("from_pf"),
        )
        return json_response(200, {"station": station, "fallbacks": ranked})
    return json_response(404, {"error": "Unknown route"})
