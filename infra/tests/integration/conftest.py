import json
import os
from pathlib import Path

import boto3
import pytest


@pytest.fixture
def aws_region():
    """Get AWS region from environment or use default."""
    return os.getenv("AWS_REGION", "eu-west-2")


@pytest.fixture
def load_event():
    """Fixture that returns a function to load events from JSON files."""
    def _load_event(event_file_path: Path) -> dict:
        """Load event from a JSON file."""
        with open(event_file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    
    return _load_event


@pytest.fixture
def invoke_lambda(aws_region):
    """Fixture that returns a function to invoke Lambda functions."""
    def _invoke_lambda(function_name: str, payload: dict) -> dict:
        """Invoke a Lambda function synchronously."""
        client = boto3.client("lambda", region_name=aws_region)
        
        try:
            resp = client.invoke(
                FunctionName=function_name,
                InvocationType="RequestResponse",
                Payload=json.dumps(payload).encode("utf-8"),
            )
        except client.exceptions.ResourceNotFoundException:
            pytest.skip(f"Lambda function '{function_name}' not found - stack may not be deployed")
        
        payload_stream = resp.get("Payload")
        if payload_stream is None:
            raise AssertionError("No payload returned from Lambda")
        
        payload_bytes = payload_stream.read()
        return json.loads(payload_bytes)
    
    return _invoke_lambda
