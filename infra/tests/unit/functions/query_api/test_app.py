import pytest
from unittest.mock import patch

from infra.functions.query_api.app import parse_athena_results


@pytest.fixture(autouse=True)
def mock_env_vars():
    """Mock environment variables for all tests."""
    with patch.dict("os.environ", {
        "ATHENA_DATABASE": "test_db",
        "ATHENA_RESULTS_BUCKET": "test-results-bucket",
        "DATA_LAKE_BUCKET": "test-data-bucket",
    }):
        yield


@pytest.mark.parametrize(
    "results,expected_columns,expected_data",
    [
        # Empty results
        ({"ResultSet": {"Rows": []}}, [], []),
        # Single row
        (
            {
                "ResultSet": {
                    "Rows": [
                        {
                            "Data": [
                                {"VarCharValue": "user_id"},
                                {"VarCharValue": "event_type"},
                                {"VarCharValue": "count"},
                            ]
                        },
                        {
                            "Data": [
                                {"VarCharValue": "user123"},
                                {"VarCharValue": "page_view"},
                                {"VarCharValue": "42"},
                            ]
                        },
                    ]
                }
            },
            ["user_id", "event_type", "count"],
            [{"user_id": "user123", "event_type": "page_view", "count": "42"}],
        ),
        # With NULL values
        (
            {
                "ResultSet": {
                    "Rows": [
                        {
                            "Data": [
                                {"VarCharValue": "user_id"},
                                {"VarCharValue": "session_id"},
                            ]
                        },
                        {"Data": [{"VarCharValue": "user123"}, {}]},
                        {"Data": [{}, {"VarCharValue": "sess456"}]},
                    ]
                }
            },
            ["user_id", "session_id"],
            [
                {"user_id": "user123", "session_id": None},
                {"user_id": None, "session_id": "sess456"},
            ],
        ),
        # Header only (no data rows)
        (
            {
                "ResultSet": {
                    "Rows": [
                        {
                            "Data": [
                                {"VarCharValue": "event_type"},
                                {"VarCharValue": "count"},
                            ]
                        }
                    ]
                }
            },
            ["event_type", "count"],
            [],
        ),
    ],
    ids=[
        "empty_results",
        "single_row",
        "with_nulls",
        "header_only",
    ],
)
def test_parse_athena_results(results, expected_columns, expected_data):
    """Test parsing various Athena result formats."""
    parsed = parse_athena_results(results)

    assert parsed["columns"] == expected_columns
    assert parsed["data"] == expected_data
