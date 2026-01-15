from unittest.mock import patch, MagicMock
from infra.functions.event_ingestion.app import lambda_handler


def test_lambda_success_valid_event():
    """Test Lambda handler returns 200 for valid event with all required fields."""
    event = {
        "user_id": "user123",
        "event_type": "page_view",
        "timestamp": "2026-01-15T10:30:00Z",
        "properties": {"page": "/home", "referrer": "/"},
        "session_id": "session456",
        "client_type": "web",
    }
    
    with patch("boto3.client") as mock_boto_client:
        mock_firehose = MagicMock()
        mock_boto_client.return_value = mock_firehose
        mock_firehose.put_record.return_value = {"RecordId": "test-record-id"}
        
        response = lambda_handler(event, None)

        assert response.get("statusCode") == 200
        assert "Event ingested successfully" in response.get("body", "")
        # Verify Firehose was called
        mock_firehose.put_record.assert_called_once()


def test_lambda_fail_missing_user_id():
    """Test Lambda handler returns 400 when user_id is missing."""
    event = {
        "event_type": "page_view",
        "timestamp": "2026-01-15T10:30:00Z",
        "properties": {"page": "/home"},
        "session_id": "session456",
        "client_type": "web",
    }
    response = lambda_handler(event, None)

    assert response.get("statusCode") == 400
    assert "Invalid event data" in response.get("body", "")


def test_lambda_fail_missing_event_type():
    """Test Lambda handler returns 400 when event_type is missing."""
    event = {
        "user_id": "user123",
        "timestamp": "2026-01-15T10:30:00Z",
        "properties": {"page": "/home"},
        "session_id": "session456",
        "client_type": "web",
    }
    response = lambda_handler(event, None)

    assert response.get("statusCode") == 400
    assert "Invalid event data" in response.get("body", "")


def test_lambda_fail_empty_event():
    """Test Lambda handler returns 400 for empty event."""
    event = {}
    response = lambda_handler(event, None)

    assert response.get("statusCode") == 400
    assert "Invalid event data" in response.get("body", "")
