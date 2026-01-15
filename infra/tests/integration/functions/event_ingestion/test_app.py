import json
import os
from pathlib import Path

from dotenv import load_dotenv
import boto3

load_dotenv()

TEST_EVENT_PATH = Path(__file__).parent / "event.json"
FUNCTION_NAME = "ApiStack-event_ingestion"
REGION = os.getenv("AWS_REGION", "eu-west-2")


def load_event():
    with open(TEST_EVENT_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_app():
    """Invoke the deployed Lambda synchronously and assert expected response."""
    event = load_event()
    client = boto3.client("lambda", region_name=REGION)
    try:
        resp = client.invoke(
            FunctionName=FUNCTION_NAME,
            InvocationType="RequestResponse",
            Payload=json.dumps(event).encode("utf-8"),
        )
    except client.exceptions.ResourceNotFoundException:
        assert False, "Lambda function not found"

    payload_stream = resp.get("Payload")
    assert payload_stream is not None, "No payload returned from Lambda"

    payload_bytes = payload_stream.read()
    payload = json.loads(payload_bytes)

    assert isinstance(payload, dict)
    assert payload.get("statusCode") == 200
