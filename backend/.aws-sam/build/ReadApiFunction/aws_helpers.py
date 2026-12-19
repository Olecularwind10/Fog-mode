"""Lazy AWS and DynamoDB helpers for the serverless backend."""

from datetime import datetime, timedelta, timezone
import json
import os
import re
from decimal import Decimal


ENV_DEFAULTS = {
    "TRIPS_TABLE": "FogMode-Trips",
    "TRIP_EVENTS_TABLE": "FogMode-TripEvents",
    "STATION_GRAPHS_TABLE": "FogMode-StationGraphs",
    "TRAINS_CACHE_TABLE": "FogMode-TrainsCache",
    "ALERTS_TOPIC_ARN": "",
    "EVALUATE_LAMBDA_ARN": "",
    "SCHEDULER_ROLE_ARN": "",
    "RAILRADAR_API_KEY": "",
    "TELEGRAM_BOT_TOKEN": "",
    "DEFAULT_TELEGRAM_CHAT_ID": "",
    "TRANSIT_MODE": "sim",
}


def env(name, default=None):
    if default is None:
        default = ENV_DEFAULTS.get(name, "")
    return os.getenv(name, default)


def get_dynamodb_resource():
    import boto3
    return boto3.resource("dynamodb", region_name=env("AWS_REGION", "ap-south-1"))


def get_table(env_name):
    return get_dynamodb_resource().Table(env(env_name))


def get_sns_client():
    import boto3
    return boto3.client("sns", region_name=env("AWS_REGION", "ap-south-1"))


def get_scheduler_client():
    import boto3
    return boto3.client("scheduler", region_name=env("AWS_REGION", "ap-south-1"))


def to_dynamo(obj):
    if obj is None:
        return None
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, Decimal):
        return obj
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, int):
        return obj
    if isinstance(obj, (str, bytes)):
        return obj
    if isinstance(obj, list):
        return [to_dynamo(value) for value in obj]
    if isinstance(obj, tuple):
        return [to_dynamo(value) for value in obj]
    if isinstance(obj, dict):
        return {str(key): to_dynamo(value) for key, value in obj.items()}
    return str(obj)


def from_dynamo(obj):
    if isinstance(obj, Decimal):
        return int(obj) if obj == obj.to_integral_value() else float(obj)
    if isinstance(obj, list):
        return [from_dynamo(value) for value in obj]
    if isinstance(obj, dict):
        return {key: from_dynamo(value) for key, value in obj.items()}
    return obj


def json_response(status_code, body):
    return {
        "statusCode": int(status_code),
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
        },
        "body": json.dumps(body, ensure_ascii=False, default=str),
    }


def _schedule_name(trip_id):
    name = re.sub(r"[^A-Za-z0-9_.-]", "-", str(trip_id).strip())
    name = re.sub(r"-+", "-", name).strip("-")
    return ("fogmode-" + name)[:64]


def schedule_next_poll(trip_id, delay_seconds, scheduler_client=None, target_arn=None, role_arn=None):
    delay_seconds = int(delay_seconds)
    if delay_seconds < 60:
        raise ValueError("delay_seconds must be at least 60")
    if scheduler_client is not None:
        scheduler = scheduler_client
    else:
        import boto3
        scheduler = boto3.client("scheduler", region_name=env("AWS_REGION", "ap-south-1"))
    execute_at = datetime.now(timezone.utc) + timedelta(seconds=delay_seconds)
    expression = "at(" + execute_at.strftime("%Y-%m-%dT%H:%M:%S") + ")"
    name = _schedule_name(trip_id)
    request = {
        "Name": name,
        "ScheduleExpression": expression,
        "ScheduleExpressionTimezone": "UTC",
        "ActionAfterCompletion": "DELETE",
        "FlexibleTimeWindow": {"Mode": "OFF"},
        "Target": {
            "Arn": target_arn or env("EVALUATE_LAMBDA_ARN"),
            "RoleArn": role_arn or env("SCHEDULER_ROLE_ARN"),
        },
        "Payload": json.dumps({"trip_id": trip_id, "source": "scheduler"}),
    }
    if not request["Target"]["Arn"] or not request["Target"]["RoleArn"]:
        raise ValueError("Target ARN and scheduler role ARN are required")
    try:
        return scheduler.create_schedule(**request)
    except Exception as error:
        code = getattr(error, "response", {}).get("Error", {}).get("Code", "")
        if code == "ConflictException":
            return scheduler.update_schedule(**request)
        raise


def cancel_poll_schedule(trip_id, scheduler_client=None):
    if scheduler_client is not None:
        scheduler = scheduler_client
    else:
        import boto3
        scheduler = boto3.client("scheduler", region_name=env("AWS_REGION", "ap-south-1"))
    try:
        return scheduler.delete_schedule(Name=_schedule_name(trip_id))
    except Exception as error:
        code = getattr(error, "response", {}).get("Error", {}).get("Code", "")
        if code == "ResourceNotFoundException":
            return None
        raise


def commit_trip_eval_atomic(trips_table, trip_id, expected_version, updated_fields):
    fields = to_dynamo(updated_fields)
    expression_names = {}
    expression_values = {":expected": to_dynamo(expected_version), ":one": 1}
    updates = []
    for index, (key, value) in enumerate(fields.items()):
        name = f"#field{index}"
        placeholder = f":field{index}"
        expression_names[name] = str(key)
        expression_values[placeholder] = value
        updates.append(f"{name} = {placeholder}")
    updates.append("eval_version = if_not_exists(eval_version, :zero) + :one")
    expression_values[":zero"] = 0
    condition = "eval_version = :expected" if int(expected_version) != 0 else "attribute_not_exists(eval_version)"
    try:
        trips_table.update_item(
            Key={"trip_id": trip_id},
            UpdateExpression="SET " + ", ".join(updates),
            ConditionExpression=condition,
            ExpressionAttributeNames=expression_names,
            ExpressionAttributeValues=expression_values,
        )
        return True
    except Exception as error:
        code = getattr(error, "response", {}).get("Error", {}).get("Code", "")
        if code == "ConditionalCheckFailedException":
            return False
        raise
