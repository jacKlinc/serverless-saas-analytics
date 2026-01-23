import asyncio
import gzip
import json
import logging
from typing import Any, Dict
from datetime import datetime, timezone

import boto3
from pydantic import ValidationError

from infra.functions.common.schemas import UserEvent

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def parse_s3_event(event: dict) -> tuple[str, str]:
    """Extract bucket and key from S3 event."""
    record = event["Records"][0]["s3"]
    bucket = record["bucket"]["name"]
    key = record["object"]["key"]
    return bucket, key


def read_raw_data(s3_client, bucket: str, key: str) -> list[dict]:
    """Read gzip-compressed raw events from S3."""
    response = s3_client.get_object(Bucket=bucket, Key=key)

    # Decompress gzip data
    compressed_body = response["Body"].read()
    body = gzip.decompress(compressed_body).decode("utf-8")

    # Events are newline-delimited JSON (NDJSON)
    return [json.loads(line) for line in body.strip().split("\n") if line]


def transform_event(raw_event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Transform raw event to flattened schema with validation.

    Raises:
        ValidationError: If event doesn't match schema
    """

    # Validate with Pydantic
    user_event = UserEvent(**raw_event)

    # Get flattened properties (timestamp already formatted with Z)
    flattened = user_event.flatten_properties()

    # Add processing metadata
    flattened["processed_at"] = datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    flattened["processing_version"] = "1.0"

    return flattened


def write_processed_data(s3_client, bucket: str, key: str, events: list[dict]) -> None:
    """Write processed events to S3 processed/ prefix (uncompressed for querying)."""
    # Convert raw/ key to processed/ key
    processed_key = key.replace("raw/", "processed/").replace(".gz", "")

    # Write NDJSON format (uncompressed for easy querying)
    body = "\n".join(json.dumps(e) for e in events if e is not None)

    s3_client.put_object(
        Bucket=bucket,
        Key=processed_key,
        Body=body.encode("utf-8"),
        ContentType="application/x-ndjson",
    )
    logger.info("Wrote %d processed events to %s", len(events), processed_key)


async def main(event: dict, context: Any) -> dict:
    """
    Process raw analytics events from S3.

    Triggered by S3 event when Firehose writes to raw/ prefix.
    Reads raw events, validates/transforms, writes to processed/ prefix.
    """
    s3_client = boto3.client("s3")

    bucket, key = parse_s3_event(event)
    logger.info("Processing s3://%s/%s", bucket, key)

    # Read raw events
    raw_events = read_raw_data(s3_client, bucket, key)
    if not raw_events:
        return {"statusCode": 204, "body": "No events to process"}

    # Transform events
    processed_events = []
    errors = []

    for e in raw_events:
        try:
            transformed = transform_event(e)
            processed_events.append(transformed)
        except ValidationError as e:
            logger.error("Invalid event %s", e.errors())
            errors.append({"event": e, "error": str(e)})

    # Write processed events
    write_processed_data(s3_client, bucket, key, processed_events)

    logger.info("Processed %d events, %d errors", len(processed_events), len(errors))

    # Optionally write errors to errors/ prefix
    if errors:
        error_key = key.replace("raw/", "errors/")
        s3_client.put_object(
            Bucket=bucket,
            Key=error_key,
            Body=json.dumps(errors, indent=2).encode("utf-8"),
        )

    return {
        "statusCode": 200,
        "body": json.dumps(
            {
                "message": f"Processed {len(processed_events)} events",
                "bucket": bucket,
                "key": key,
                "errors": len(errors),
            }
        ),
    }


def lambda_handler(event: dict, context: Any) -> dict:
    return asyncio.run(main(event, context))
