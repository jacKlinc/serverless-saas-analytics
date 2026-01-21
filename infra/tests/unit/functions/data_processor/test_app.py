import gzip
import json
from unittest.mock import patch, MagicMock

import pytest

from infra.functions.data_processor.app import (
    transform_event,
    parse_s3_event,
    read_raw_data,
    write_processed_data,
)


@pytest.fixture
def mock_s3_compressed():
    """Create a mock S3 client factory that returns gzip-compressed NDJSON data."""

    def _create_mock(raw_events):
        """Create mock S3 with compressed data from raw_events list."""
        mock_s3 = MagicMock()
        ndjson_data = "\n".join(json.dumps(e) for e in raw_events)
        compressed_data = gzip.compress(ndjson_data.encode("utf-8"))
        mock_s3.get_object.return_value = {
            "Body": MagicMock(read=lambda: compressed_data)
        }
        return mock_s3

    return _create_mock


@pytest.mark.parametrize(
    "event,expected_event_type,expected_prop_fields",
    [
        (
            {
                "user_id": "user123",
                "event_type": "page_view",
                "timestamp": "2026-01-15T10:30:00Z",
                "properties": {"page": "/home"},
                "session_id": "sess456",
                "client_type": "web",
            },
            "page_view",
            {"prop_page": "/home"},
        ),
        (
            {
                "user_id": "user123",
                "event_type": "signup",
                "timestamp": "2026-01-15T10:30:00Z",
                "session_id": "sess456",
                "client_type": "web",
            },
            "signup",
            {},
        ),
    ],
)
def test_transform_event(event, expected_event_type, expected_prop_fields):
    """Test event transformation with flattened properties."""
    result = transform_event(event)

    assert result["user_id"] == "user123"
    assert result["event_type"] == expected_event_type
    assert result["timestamp"] == "2026-01-15T10:30:00Z"
    assert "processed_at" in result
    assert result["processing_version"] == "1.0"
    
    # Check flattened properties
    for prop_key, prop_value in expected_prop_fields.items():
        assert result[prop_key] == prop_value
    
    # Ensure no nested properties field exists
    assert "properties" not in result


def test_parse_s3_event():
    """Test S3 event parsing."""
    s3_event = {
        "Records": [
            {
                "s3": {
                    "bucket": {"name": "test-bucket"},
                    "object": {"key": "raw/2026/01/15/hour=10/data.gz"},
                }
            }
        ]
    }

    bucket, key = parse_s3_event(s3_event)

    assert bucket == "test-bucket"
    assert key == "raw/2026/01/15/hour=10/data.gz"


def test_read_raw_data(mock_s3_compressed):
    """Test reading raw data from S3."""
    raw_events = [
        {
            "user_id": "user1",
            "event_type": "page_view",
            "timestamp": "2026-01-15T10:00:00Z",
            "properties": {"page": "/home"},
            "session_id": "sess1",
            "client_type": "web",
        }
    ]
    mock_s3 = mock_s3_compressed(raw_events)

    result = read_raw_data(mock_s3, "test-bucket", "raw/data.gz")

    assert len(result) == 1
    assert result[0]["user_id"] == "user1"


def test_write_processed_data():
    """Test writing processed data to S3."""
    mock_s3 = MagicMock()

    events = [
        {
            "user_id": "user1",
            "event_type": "page_view",
            "processed_at": "2026-01-15T10:00:00Z",
        }
    ]

    write_processed_data(
        mock_s3, "test-bucket", "raw/2026/01/15/hour=10/data.gz", events
    )

    # Verify put_object was called
    mock_s3.put_object.assert_called_once()
    call_args = mock_s3.put_object.call_args
    assert "processed/" in call_args.kwargs["Key"]
    assert "data" in call_args.kwargs["Key"]


@patch("infra.functions.data_processor.app.boto3.client")
def test_lambda_handler_success(mock_boto_client, mock_s3_compressed):
    """Test lambda_handler processes events successfully."""
    from infra.functions.data_processor.app import lambda_handler

    # Mock reading from S3 (compressed with gzip)
    raw_events = [
        {
            "user_id": "user1",
            "event_type": "page_view",
            "timestamp": "2026-01-15T10:00:00Z",
            "properties": {"page": "/home"},
            "session_id": "sess1",
            "client_type": "web",
        }
    ]
    mock_s3 = mock_s3_compressed(raw_events)
    mock_boto_client.return_value = mock_s3

    # Create S3 event
    s3_event = {
        "Records": [
            {
                "s3": {
                    "bucket": {"name": "test-bucket"},
                    "object": {"key": "raw/2026/01/15/hour=10/data.gz"},
                }
            }
        ]
    }

    response = lambda_handler(s3_event, None)

    assert response["statusCode"] == 200
    assert "Processed 1 events" in response["body"]

    # Verify S3 put_object was called for processed data
    mock_s3.put_object.assert_called_once()
    call_args = mock_s3.put_object.call_args
    assert "processed/" in call_args.kwargs["Key"]


@patch("infra.functions.data_processor.app.boto3.client")
def test_lambda_handler_empty_data(mock_boto_client, mock_s3_compressed):
    """Test lambda_handler with no events."""
    from infra.functions.data_processor.app import lambda_handler

    mock_s3 = mock_s3_compressed([])  # Empty list creates empty NDJSON
    mock_boto_client.return_value = mock_s3

    s3_event = {
        "Records": [
            {
                "s3": {
                    "bucket": {"name": "test-bucket"},
                    "object": {"key": "raw/2026/01/15/hour=10/empty.gz"},
                }
            }
        ]
    }

    response = lambda_handler(s3_event, None)

    assert response["statusCode"] == 204
