import json
from unittest.mock import MagicMock, patch

import pytest

from infra.functions.docs_parser.app import lambda_handler


def _make_sqs_event(bucket: str, key: str) -> dict:
    """Build a minimal SQS event wrapping an S3 PUT notification."""
    s3_notification = {
        "Records": [{"s3": {"bucket": {"name": bucket}, "object": {"key": key}}}]
    }
    return {"Records": [{"body": json.dumps(s3_notification)}]}


def _mock_s3(content: str) -> MagicMock:
    """Return a mock S3 client whose get_object yields `content`."""
    mock_s3 = MagicMock()
    mock_s3.get_object.return_value = {"Body": MagicMock(read=lambda: content.encode())}
    return mock_s3


@patch("infra.functions.docs_parser.app.boto3.client")
def test_valid_csv_returns_ok(mock_boto_client):
    mock_boto_client.return_value = _mock_s3("id,name,value\n1,test,100\n")
    event = _make_sqs_event("my-bucket", "uploads/good.csv")

    result = lambda_handler(event, None)

    assert result == {"status": "ok"}


@patch("infra.functions.docs_parser.app.boto3.client")
def test_missing_headers_raises(mock_boto_client):
    mock_boto_client.return_value = _mock_s3(
        "NOT_A_VALID_CSV\nno_required_headers_here\n"
    )
    event = _make_sqs_event("my-bucket", "uploads/bad.csv")

    with pytest.raises(ValueError, match="missing required headers"):
        lambda_handler(event, None)


@patch("infra.functions.docs_parser.app.boto3.client")
def test_partial_headers_raises(mock_boto_client):
    """A CSV with only some required headers should also fail."""
    mock_boto_client.return_value = _mock_s3("id,name\n1,test\n")
    event = _make_sqs_event("my-bucket", "uploads/partial.csv")

    with pytest.raises(ValueError, match="missing required headers"):
        lambda_handler(event, None)


@patch("infra.functions.docs_parser.app.boto3.client")
def test_url_encoded_key_is_decoded(mock_boto_client):
    """Keys with URL-encoded characters (e.g. spaces as +) must be decoded before S3 call."""
    mock_s3 = _mock_s3("id,name,value\n1,test,100\n")
    mock_boto_client.return_value = mock_s3
    event = _make_sqs_event("my-bucket", "uploads/my+file.csv")

    lambda_handler(event, None)

    mock_s3.get_object.assert_called_once_with(
        Bucket="my-bucket", Key="uploads/my file.csv"
    )


@patch("infra.functions.docs_parser.app.boto3.client")
def test_extra_headers_are_allowed(mock_boto_client):
    """CSVs with additional columns beyond the required set should succeed."""
    mock_boto_client.return_value = _mock_s3("id,name,value,extra\n1,test,100,bonus\n")
    event = _make_sqs_event("my-bucket", "uploads/extra_cols.csv")

    result = lambda_handler(event, None)

    assert result == {"status": "ok"}
