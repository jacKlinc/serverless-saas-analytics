import os


from dotenv import load_dotenv
import requests
import pytest

load_dotenv()


@pytest.fixture
def api_endpoint():
    """Fixture to provide the API endpoint URL."""
    return os.getenv("API_ENDPOINT")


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
