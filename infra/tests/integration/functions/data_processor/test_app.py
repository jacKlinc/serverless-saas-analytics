import json

import pytest


@pytest.fixture
def s3_event():
    """Create an S3 event that triggers the data processor Lambda."""
    key = "raw/2026/01/23/18/IngestionStack-analytics-data-firehose-1-2026-01-23-18-06-01-d1d52e4e-9326-4e4b-90e8-4817fe2298a0.gz"
    return {
        "Records": [
            {
                "s3": {
                    "bucket": {"name": "storagestack-analytics-data-lake"},
                    "object": {"key": key},
                }
            }
        ]
    }


def test_data_processor_success(invoke_lambda, s3_event):
    """Test data processor Lambda transforms S3 events successfully."""
    response = invoke_lambda("ProcessingStack-data_processor", s3_event)

    assert response.get("statusCode") == 200
    body = json.loads(response.get("body"))
    assert "Processed 1 events" in body.get("message")
