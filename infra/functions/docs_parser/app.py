import asyncio
import csv
import io
import json
from typing import Any
from urllib.parse import unquote_plus

import boto3

REQUIRED_HEADERS = {"id", "name", "value"}


async def main(event: dict, context: Any) -> dict:
    """Process an SQS batch of S3 PUT notifications and validate each CSV.

    Triggered via the chain: S3 PUT → SNS → SQS → Lambda ESM.
    Each SQS record body is a raw S3 event JSON (SNS raw_message_delivery=True).

    For every uploaded object, the CSV is fetched from S3 and checked for the
    presence of REQUIRED_HEADERS. A ValueError is raised on the first missing
    header, causing the SQS message to exhaust its receive count and route to
    the dead-letter queue.

    Args:
        event: SQS event containing one or more S3 PUT notification records.
        context: Lambda context object (unused).

    Returns:
        {"status": "ok"} when all CSVs pass validation.

    Raises:
        ValueError: If any CSV is missing one or more required headers.
    """
    s3 = boto3.client("s3")

    for sqs_record in event["Records"]:
        s3_event = json.loads(sqs_record["body"])
        for s3_record in s3_event["Records"]:
            bucket = s3_record["s3"]["bucket"]["name"]
            key = unquote_plus(s3_record["s3"]["object"]["key"])

            response = s3.get_object(Bucket=bucket, Key=key)
            content = response["Body"].read().decode("utf-8")

            reader = csv.DictReader(io.StringIO(content))
            headers = set(reader.fieldnames or [])
            missing = REQUIRED_HEADERS - headers
            if missing:
                raise ValueError(f"CSV {key!r} is missing required headers: {missing}")

    return {"status": "ok"}


def lambda_handler(event: dict, context: Any) -> dict:
    return asyncio.run(main(event, context))
