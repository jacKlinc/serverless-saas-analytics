import json
from pathlib import Path

import pytest


TEST_EVENTS_PATH = Path(__file__).parent / "events.json"
# TODO move these to conftest
STACK_NAME = "ApiStack"
DATA_PROCESSOR_FUNCTION_NAME = f"{STACK_NAME}-data_processor"
S3_BUCKET_NAME = f"{STACK_NAME.lower()}-analytics-data-lake"


@pytest.fixture
def s3_event():
    """Create an S3 event that triggers the data processor Lambda."""
    key = "raw/2026/01/17/18/ApiStack-analytics-data-firehose-3-2026-01-17-18-33-03-009ee4c4-0440-4180-b978-6fe1c0286d8d.gz"
    return {
        "Records": [
            {"s3": {"bucket": {"name": S3_BUCKET_NAME}, "object": {"key": key}}}
        ]
    }


def test_data_processor_success(invoke_lambda, s3_event):
    """Test data processor Lambda transforms S3 events successfully."""
    response = invoke_lambda(DATA_PROCESSOR_FUNCTION_NAME, s3_event)

    assert response.get("statusCode") == 200
    body = json.loads(response.get("body"))
    assert "Processed 1 events" in body.get("message")
