import asyncio
import json
import logging
from dataclasses import dataclass
from json import JSONDecodeError

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)


@dataclass
class EventType:
    """
    **Supported Event Types:**
    - `page_view` - User views a page
    - `signup` - New user registration
    - `login` - User authentication
    - `product_view` - Product detail page view
    - `add_to_cart` - Item added to cart
    - `purchase` - Completed transaction
    - `feature_used` - Specific feature interaction
    - `session_start` - New session begins
    - `session_end` - Session concludes
    """

    PAGE_VIEW: str = "page_view"
    SIGNUP: str = "signup"
    LOGIN: str = "login"
    PRODUCT_VIEW: str = "product_view"
    ADD_TO_CART: str = "add_to_cart"
    PURCHASE: str = "purchase"
    FEATURE_USED: str = "feature_used"
    SESSION_START: str = "session_start"
    SESSION_END: str = "session_end"


@dataclass
class UserEvent:
    user_id: str
    event_type: str
    timestamp: str
    properties: dict
    session_id: str
    client_type: str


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
        UserEvent(**body)
        logger.info("Event validation passed")
    except (TypeError, JSONDecodeError, ValueError) as ex:
        logger.error("Invalid event data: %s", str(ex))
        return {"statusCode": 400, "body": json.dumps({"error": "Invalid event data"})}

    firehose_client = boto3.client("firehose")
    firehose_client.put_record(
        DeliveryStreamName="IngestionStack-analytics-data-firehose",
        Record={"Data": json.dumps(body).encode("utf-8")},
    )

    logger.info("Event sent to Firehose: %s", json.dumps(body))
    return {
        "statusCode": 200,
        "body": json.dumps({"message": "Event ingested successfully"}),
    }


def lambda_handler(event, context):
    return asyncio.run(main(event, context))
