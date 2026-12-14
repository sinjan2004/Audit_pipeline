import csv
import io
import json
import os
from datetime import datetime, timezone
import boto3

s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["AUDIT_TABLE"])


def parse_rows(key: str, raw_bytes: bytes) -> list[dict]:
    text = raw_bytes.decode("utf-8")
    if key.endswith(".json"):
        data = json.loads(text)
        if not isinstance(data, list):
            raise ValueError("JSON root must be a list of objects.")
        return data
    if key.endswith(".csv"):
        reader = csv.DictReader(io.StringIO(text))
        return list(reader)
    raise ValueError(f"Unsupported file extension for key: {key}")


def lambda_handler(event: dict, context: object) -> dict:
    processed = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = record["s3"]["object"]["key"]

        obj = s3.get_object(Bucket=bucket, Key=key)
        rows = parse_rows(key, obj["Body"].read())

        audit_item = {
            "fileKey": key,
            "processedAt": datetime.now(timezone.utc).isoformat(),
            "recordCount": len(rows),
            "status": "PROCESSED",
        }
        table.put_item(Item=audit_item)
        processed.append(audit_item)

    return {"statusCode": 200, "processed": processed}
