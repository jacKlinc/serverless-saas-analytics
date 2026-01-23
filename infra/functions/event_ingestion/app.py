import asyncio
import json
import logging
import os
from typing import Any, Dict

import boto3
from pydantic import ValidationError

from infra.functions.common.schemas import UserEvent

logger = logging.getLogger()
logger.setLevel(logging.INFO)


async def main(event: dict, context):
    """Lambda function to ingest analytics events via API Gateway and send to Kinesis Firehose."""
    logger.info("Received event: %s", json.dumps(event))

    try:
        # Extract body if coming from API Gateway
        if "body" in event and isinstance(event["body"], str):
            body = json.loads(event["body"])
        else:
            body = event

        logger.info("Parsed event body: %s", json.dumps(body))

        # Validate with Pydantic
        try:
            user_event = UserEvent(**body)
        except ValidationError as e:
            logger.error("Validation failed", extra={"errors": e.errors()})
            return {
                "statusCode": 400,
                "body": json.dumps(
                    {"error": "Invalid event data", "details": e.errors()}
                ),
            }

        # Send to Firehose (already flattened in data_processor)
        firehose_client = boto3.client("firehose")
        delivery_stream_name = os.environ.get("FIREHOSE_DELIVERY_STREAM_NAME")

        firehose_client.put_record(
            DeliveryStreamName=delivery_stream_name,
            Record={"Data": json.dumps(body) + "\n"},  # NDJSON format
        )

        logger.info(
            "Event sent to Firehose",
            extra={
                "user_id": user_event.user_id,
                "event_type": user_event.event_type,
                "stream": delivery_stream_name,
            },
        )

        return {
            "statusCode": 200,
            "body": json.dumps({"message": "Event ingested successfully"}),
        }

    except json.JSONDecodeError as e:
        logger.error("Invalid JSON", extra={"error": str(e)})
        return {"statusCode": 400, "body": json.dumps({"error": "Invalid JSON format"})}


def lambda_handler(event: Dict[str, Any], context) -> Dict[str, Any]:
    return asyncio.run(main(event, context))
