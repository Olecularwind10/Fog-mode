"""Deterministic alert rendering and SNS/Telegram fan-out."""

import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


def _number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def render_alert(alert_type, trip, eval_result, fallbacks=None):
    trip = dict(trip or {})
    result = dict(eval_result or {})
    leg1 = trip.get("leg1_train", trip.get("leg1", "Leg 1"))
    leg2 = trip.get("leg2_train", trip.get("leg2", "Leg 2"))
    station = trip.get("transfer_station", trip.get("station_code", "transfer station"))
    p_miss = _number(result.get("p_miss")) * 100.0
    margin = _number(result.get("margin_min"))
    sigma = _number(result.get("sigma_eff"))
    stale = _number(result.get("staleness_min"))
    top = (fallbacks or [None])[0] if fallbacks else None
    fallback_text = ""
    if top:
        fallback_text = (
            f" Top fallback: train {top.get('train_no', 'N/A')} "
            f"{top.get('train_name', '')} departs at epoch {top.get('dep_epoch', 'N/A')}."
        )

    templates = {
        "AT_RISK": ("Transfer may be missed", "Connection risk is rising."),
        "CRITICAL": ("Critical transfer risk", "Your transfer needs immediate attention."),
        "FEED_STALE": ("Live train feed is stale", "Live updates have stopped briefly."),
        "RECOVERED": ("Transfer risk recovered", "The connection risk is back under control."),
        "MISSED": ("Transfer missed", "The connection is confirmed missed."),
    }
    if alert_type not in templates:
        raise ValueError("Unsupported alert_type")
    subject_prefix, headline = templates[alert_type]
    subject = f"Fog Mode: {subject_prefix} at {station}"
    body = (
        f"{headline} {leg1} arrives at {station}; take {leg2} from platform "
        f"{trip.get('to_pf', 'N/A')}.\n"
        f"P_miss: {p_miss:.1f}% | Margin: {margin:.1f} min | "
        f"Doubt: +/-{sigma:.1f} min | Feed stale: {stale:.1f} min."
        f"{fallback_text}"
    )
    telegram_text = f"{subject}\n{body}"
    return {"subject": subject, "body": body, "telegram_text": telegram_text}


def publish_alert(sns_topic_arn, trip, eval_result, fallbacks=None, alert_type=None, sns_client=None):
    trip = dict(trip or {})
    result = dict(eval_result or {})
    alert_type = alert_type or result.get("alert_type")
    if alert_type not in ("AT_RISK", "CRITICAL", "FEED_STALE", "RECOVERED", "MISSED"):
        raise ValueError("A supported alert_type is required")
    rendered = render_alert(alert_type, trip, result, fallbacks)
    top = (fallbacks or [None])[0] if fallbacks else None
    lambda_payload = {
        "alert_type": alert_type,
        "trip_id": trip.get("trip_id", ""),
        "telegram_chat_id": trip.get("telegram_chat_id", os.getenv("DEFAULT_TELEGRAM_CHAT_ID", "")),
        "telegram_text": rendered["telegram_text"],
        "subject": rendered["subject"],
        "p_miss": result.get("p_miss", 0.0),
        "margin_min": result.get("margin_min", 0.0),
        "sigma_eff": result.get("sigma_eff", 0.0),
        "staleness_min": result.get("staleness_min", 0.0),
        "top_fallback": top,
    }
    message = json.dumps({
        "default": rendered["body"],
        "lambda": json.dumps(lambda_payload),
    })
    attributes = {
        "alert_type": {"DataType": "String", "StringValue": alert_type},
        "trip_id": {"DataType": "String", "StringValue": str(trip.get("trip_id", ""))},
    }
    chat_id = lambda_payload["telegram_chat_id"]
    if chat_id:
        attributes["telegram_chat_id"] = {"DataType": "String", "StringValue": str(chat_id)}

    if sns_client is not None:
        sns = sns_client
    else:
        import boto3
        sns = boto3.client("sns", region_name=os.getenv("AWS_REGION", "ap-south-1"))
    # Indian SMS via SNS requires TRAI DLT PEID/template/sender/telemarketer/corporate setup;
    # use Email plus Telegram webhook for demo delivery while remaining SMS-ready.
    return sns.publish(
        TopicArn=sns_topic_arn,
        MessageStructure="json",
        Message=message,
        Subject=rendered["subject"],
        MessageAttributes=attributes,
    )


def send_telegram_message(bot_token, chat_id, text):
    if not bot_token or not chat_id:
        return {"ok": False, "status": None, "error": "Missing bot token or chat ID"}
    url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
    payload = json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8")
    request = Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(request, timeout=6) as response:
            status = response.status
            data = json.loads(response.read().decode("utf-8"))
            return {"ok": bool(data.get("ok", False)), "status": status, "error": None}
    except HTTPError as error:
        return {"ok": False, "status": error.code, "error": "Telegram HTTP error"}
    except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError):
        return {"ok": False, "status": None, "error": "Telegram request failed"}
