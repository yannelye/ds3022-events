"""Data Project 4: badge-reader files -> Lambda -> DynamoDB -> API."""

import json
import logging
import os
from datetime import datetime, timezone

import boto3
from chalice import BadRequestError, Chalice, NotFoundError

from chalicelib import model, validate

app = Chalice(app_name="access-events")
app.log.setLevel(logging.INFO)

BUCKET = os.environ.get("APP_BUCKET_NAME", "")
ACCESS_TABLE = os.environ.get("ACCESS_TABLE", "access")
FILELOG_TABLE = os.environ.get("FILELOG_TABLE", "file_log")

s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")


@app.on_s3_event(bucket=BUCKET, events=["s3:ObjectCreated:*"], suffix=".json")
def on_file(event):
    """Process one uploaded badge-reader file."""

    key = event.key
    app.log.info(f"New object s3://{event.bucket}/{key}")

    # B1: Read the uploaded object
    response = s3.get_object(
        Bucket=event.bucket,
        Key=key
    )

    body = response["Body"].read()

    try:
        document = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        rejected = [
            {"index": None, "reason": "invalid JSON"}
        ]

        log_file(key, "rejected", 0, rejected)

        return {
            "status": "rejected",
            "valid": 0,
            "rejected": 1
        }

    # B2: Validate and normalize events
    valid, rejected = validate.split(document)

    # B3: Write valid events to DynamoDB
    table = dynamodb.Table(ACCESS_TABLE)

    for access_event in valid:
        for item in model.items_for(access_event):
            table.put_item(Item=item)

    # B4: Determine file status
    if not valid:
        status = "rejected"
    elif rejected:
        status = "partial"
    else:
        status = "ok"

    log_file(key, status, len(valid), rejected)

    summary = {
        "status": status,
        "valid": len(valid),
        "rejected": len(rejected)
    }

    app.log.info(f"Processed {key}: {summary}")

    return summary


def log_file(key, status, valid, rejected):
    """Record one row per uploaded file."""

    dynamodb.Table(FILELOG_TABLE).put_item(Item={
        "file_key": key,
        "processed_at": datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        ),
        "status": status,
        "valid": valid,
        "rejected": len(rejected),
        "reasons": [r["reason"] for r in rejected][:10],
    })


@app.route("/buildings/{code}/access", methods=["GET"])
def building_access(code):
    """P1: Building accesses on a UTC day, oldest first."""
    raise NotImplementedError("P1")  # TODO D1


@app.route("/buildings/{code}/after-hours", methods=["GET"])
def building_after_hours(code):
    """Granted accesses during after-hours."""
    raise NotImplementedError("after-hours")  # TODO D2


@app.route("/users/{user}/access", methods=["GET"])
def user_access(user):
    """P2: Latest N accesses of a user, newest first."""
    raise NotImplementedError("P2")  # TODO D3


@app.route("/events/{event_id}", methods=["GET"])
def get_event(event_id):
    """P3: Retrieve one event by its ID."""

    table = dynamodb.Table(ACCESS_TABLE)

    response = table.get_item(
        Key={
            "PK": f"EVENT#{event_id}",
            "SK": "DETAIL"
        }
    )

    item = response.get("Item")

    if item is None:
        raise NotFoundError("Event not found")

    return model.public(item)

@app.route("/files", methods=["GET"])
def files():
    """Return the processing log, newest first."""

    items = dynamodb.Table(FILELOG_TABLE).scan()["Items"]

    out = [
        {
            k: (int(v) if k in ("valid", "rejected") else v)
            for k, v in i.items()
        }
        for i in items
    ]

    return sorted(
        out,
        key=lambda x: x["processed_at"],
        reverse=True
    )