import argparse
import sys


def resolve_output(cfn, logical_name):
    response = cfn.describe_stacks(StackName=logical_name)
    outputs = response["Stacks"][0].get("Outputs", [])
    return {item["OutputKey"]: item["OutputValue"] for item in outputs}


def build_static_items():
    import seed_data
    graph_items = []
    for code, graph in seed_data.STATION_GRAPHS.items():
        item = dict(graph)
        item["station_code"] = code
        graph_items.append(item)
    cache_items = []
    for train in seed_data.TRAINS_SEED:
        item = dict(train)
        item["cache_key"] = f"SEED#TRAIN#{train['train_no']}"
        cache_items.append(item)
    cache_items.append({
        "cache_key": "SEED#PRESETS",
        "presets": seed_data.PRESETS,
        "synthetic_sample_for_dev": True,
    })
    for scenario_id, scenario in seed_data.SCENARIOS.items():
        item = dict(scenario)
        item["cache_key"] = f"SEED#SCENARIO#{scenario_id}"
        cache_items.append(item)
    return graph_items, cache_items


def main(argv=None):
    parser = argparse.ArgumentParser(description="Seed Fog Mode DynamoDB static data")
    parser.add_argument("--stack-name", default="fog-mode")
    parser.add_argument("--region", default="ap-south-1")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)

    graph_items, cache_items = build_static_items()
    print(f"StationGraphs: {len(graph_items)} rows")
    print(f"TrainsCache: {len(cache_items)} rows")
    for item in graph_items[:2]:
        print("  StationGraphs sample:", item["station_code"])
    for item in cache_items[:3]:
        print("  TrainsCache sample:", item["cache_key"])
    if any("ttl" in item for item in cache_items):
        raise RuntimeError("Static seed rows must not contain ttl")

    if args.dry_run:
        return 0

    import boto3
    from aws_helpers import to_dynamo
    cfn = boto3.client("cloudformation", region_name=args.region)
    outputs = resolve_output(cfn, args.stack_name)
    dynamodb = boto3.resource("dynamodb", region_name=args.region)
    graphs_table = dynamodb.Table(outputs["StationGraphsTableName"])
    cache_table = dynamodb.Table(outputs["TrainsCacheTableName"])
    with graphs_table.batch_writer() as batch:
        for item in graph_items:
            batch.put_item(Item=to_dynamo(item))
    with cache_table.batch_writer() as batch:
        for item in cache_items:
            batch.put_item(Item=to_dynamo(item))
    print("StationGraphs written:", len(graph_items))
    print("TrainsCache written:", len(cache_items))
    return 0


if __name__ == "__main__":
    sys.exit(main())
