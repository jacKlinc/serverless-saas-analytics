import json

import pytest


# TODO: Move to conftest
STACK_NAME = "QueryStack"
QUERY_API_FUNCTION_NAME = f"{STACK_NAME}-query-api"
GLUE_DATABASE = "analytics_db"
GLUE_TABLE = "events_processed"


def test_query_api_valid_query(invoke_lambda):
    """Test query API with a valid Athena query."""
    event = {
        "query": f"SELECT COUNT(*) as total_events FROM {GLUE_DATABASE}.{GLUE_TABLE} LIMIT 10"
    }

    response = invoke_lambda(QUERY_API_FUNCTION_NAME, event)

    assert response.get("statusCode") == 200
    body = json.loads(response.get("body"))
    assert body["message"] == "Query executed successfully"
    assert "results" in body
    assert "columns" in body["results"]
    assert "data" in body["results"]
    assert body["row_count"] >= 0


def test_query_api_group_by_event_type(invoke_lambda):
    """Test query API with GROUP BY aggregation."""
    event = {
        "query": f"SELECT event_type, COUNT(*) as count FROM {GLUE_DATABASE}.{GLUE_TABLE} GROUP BY event_type LIMIT 10"
    }

    response = invoke_lambda(QUERY_API_FUNCTION_NAME, event)

    assert response.get("statusCode") == 200
    body = json.loads(response.get("body"))
    assert body["message"] == "Query executed successfully"
    assert "results" in body


def test_query_api_missing_query_parameter(invoke_lambda):
    """Test query API with missing query parameter."""
    event = {}

    response = invoke_lambda(QUERY_API_FUNCTION_NAME, event)

    assert response.get("statusCode") == 400
    body = json.loads(response.get("body"))
    assert "error" in body
    assert "Missing 'query' parameter" in body["error"]
