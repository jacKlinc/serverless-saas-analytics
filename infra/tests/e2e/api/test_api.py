import os

import boto3
import requests
import pytest


def get_api_endpoint():
    """Retrieve API Gateway endpoint from CloudFormation stack outputs."""
    stack_name = os.getenv("CDK_STACK_NAME", "ApiStack")
    region = os.getenv("AWS_REGION", "eu-west-2")

    cfn_client = boto3.client("cloudformation", region_name=region)
    try:
        response = cfn_client.describe_stacks(StackName=stack_name)
        stack = response["Stacks"][0]
        outputs = {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}

        api_endpoint = outputs.get("AnalyticsApiEndpoint")
        if not api_endpoint:
            pytest.skip(
                f"Stack '{stack_name}' not deployed or missing AnalyticsApiEndpoint output"
            )

        return api_endpoint
    except cfn_client.exceptions.ClientError as e:
        pytest.skip(f"Stack '{stack_name}' not found: {e}")
        return


@pytest.fixture
def api_endpoint():
    """Fixture to provide the API endpoint URL."""
    return os.getenv("API_ENDPOINT") or get_api_endpoint()


@pytest.fixture
def valid_event():
    """Fixture to provide a valid analytics event."""
    return {
        "user_id": "user123",
        "event_type": "page_view",
        "timestamp": "2026-01-15T10:30:00Z",
        "properties": {"page": "/home", "referrer": "/"},
        "session_id": "session456",
        "client_type": "web",
    }


def test_api_post_valid_event(api_endpoint, valid_event):
    """Test POST /events with valid event data."""
    response = requests.post(
        f"{api_endpoint}/events",
        json=valid_event,
        timeout=10,
    )

    assert response.status_code == 200
