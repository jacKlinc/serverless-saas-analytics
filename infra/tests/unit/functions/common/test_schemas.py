from datetime import datetime, timezone, timedelta

import pytest
from pydantic import ValidationError

from infra.functions.common.schemas import UserEvent, EventType, ClientType


class TestUserEventValidation:
    """Test UserEvent Pydantic model validation."""

    def test_valid_page_view_event(self):
        """Valid page_view event passes validation."""
        event = UserEvent(
            user_id="user_123",
            event_type=EventType.PAGE_VIEW,
            timestamp=datetime.now(timezone.utc),
            session_id="sess_abc123",
            client_type=ClientType.WEB,
            properties={"page": "/dashboard", "referrer": "/login"},
        )

        assert event.user_id == "user_123"
        assert event.event_type == EventType.PAGE_VIEW
        assert event.client_type == ClientType.WEB
        assert event.properties["page"] == "/dashboard"

    def test_valid_purchase_event(self):
        """Valid purchase event with revenue passes validation."""
        event = UserEvent(
            user_id="user_456",
            event_type=EventType.PURCHASE,
            timestamp=datetime.now(timezone.utc),
            session_id="sess_xyz",
            client_type=ClientType.MOBILE,
            properties={"revenue": 99.99, "items": 2, "payment_method": "credit_card"},
        )

        assert event.event_type == EventType.PURCHASE
        assert event.properties["revenue"] == 99.99

    @pytest.mark.parametrize(
        "field_to_omit,expected_field",
        [
            ("user_id", "user_id"),
            ("timestamp", "timestamp"),
            ("event_type", "event_type"),
            ("session_id", "session_id"),
            ("client_type", "client_type"),
        ],
    )
    def test_missing_required_fields(self, field_to_omit, expected_field):
        """Missing required fields raise ValidationError."""
        base_data = {
            "user_id": "user_123",
            "event_type": EventType.PAGE_VIEW,
            "timestamp": datetime.now(timezone.utc),
            "session_id": "sess_abc",
            "client_type": ClientType.WEB,
        }

        # Remove the field to test
        del base_data[field_to_omit]

        with pytest.raises(ValidationError) as exc_info:
            UserEvent(**base_data)

        errors = exc_info.value.errors()
        assert any(e["loc"] == (expected_field,) for e in errors)
        assert any(e["type"] == "missing" for e in errors)

    @pytest.mark.parametrize(
        "invalid_field,invalid_value,expected_field",
        [
            ("event_type", "invalid_type", "event_type"),
            ("client_type", "invalid_client", "client_type"),
            ("event_type", "page-view", "event_type"),  # Wrong format
            ("client_type", "desktop", "client_type"),  # Not in enum
        ],
    )
    def test_invalid_enum_values(self, invalid_field, invalid_value, expected_field):
        """Invalid enum values raise ValidationError."""
        base_data = {
            "user_id": "user_123",
            "event_type": EventType.PAGE_VIEW,
            "timestamp": datetime.now(timezone.utc),
            "session_id": "sess_abc",
            "client_type": ClientType.WEB,
        }

        base_data[invalid_field] = invalid_value

        with pytest.raises(ValidationError) as exc_info:
            UserEvent(**base_data)

        errors = exc_info.value.errors()
        assert any(expected_field in str(e["loc"]) for e in errors)

    def test_future_timestamp_raises_error(self):
        """Timestamp in future raises ValidationError."""
        future_time = datetime.now(timezone.utc) + timedelta(hours=1)

        with pytest.raises(ValidationError) as exc_info:
            UserEvent(
                user_id="user_123",
                event_type=EventType.PAGE_VIEW,
                timestamp=future_time,
                session_id="sess_abc",
                client_type=ClientType.WEB,
            )

        errors = exc_info.value.errors()
        assert any("future" in str(e["msg"]).lower() for e in errors)

    def test_timestamp_parses_iso8601(self):
        """ISO8601 string timestamp is parsed correctly."""
        event = UserEvent(
            user_id="user_123",
            event_type=EventType.PAGE_VIEW,
            timestamp="2023-10-05T14:48:00Z",
            session_id="sess_abc",
            client_type=ClientType.WEB,
        )

        assert isinstance(event.timestamp, datetime)
        assert event.timestamp.year == 2023
        assert event.timestamp.month == 10

    @pytest.mark.parametrize(
        "user_id,description",
        [("x" * 101, "too_long"), ("", "empty"), ("   ", "whitespace_only")],
    )
    def test_invalid_user_id(self, user_id, description):
        """Invalid user_id values raise ValidationError."""
        with pytest.raises(ValidationError) as exc_info:
            UserEvent(
                user_id=user_id,
                event_type=EventType.PAGE_VIEW,
                timestamp=datetime.now(timezone.utc),
                session_id="sess_abc",
                client_type=ClientType.WEB,
            )

        errors = exc_info.value.errors()
        assert any(e["loc"] == ("user_id",) for e in errors)

    def test_properties_defaults_to_empty_dict(self):
        """Properties field defaults to empty dict if not provided."""
        event = UserEvent(
            user_id="user_123",
            event_type=EventType.LOGIN,
            timestamp=datetime.now(timezone.utc),
            session_id="sess_abc",
            client_type=ClientType.WEB,
        )

        assert event.properties == {}

    def test_whitespace_stripped_from_strings(self):
        """Whitespace is stripped from string fields."""
        event = UserEvent(
            user_id="  user_123  ",
            event_type=EventType.PAGE_VIEW,
            timestamp=datetime.now(timezone.utc),
            session_id="  sess_abc  ",
            client_type=ClientType.WEB,
        )

        assert event.user_id == "user_123"
        assert event.session_id == "sess_abc"


class TestFlattenProperties:
    """Test flatten_properties method."""

    @pytest.mark.parametrize(
        "event_type,client_type,properties,expected_props",
        [
            (
                EventType.PAGE_VIEW,
                ClientType.WEB,
                {"page": "/dashboard", "referrer": "/home"},
                {"prop_page": "/dashboard", "prop_referrer": "/home"},
            ),
            (
                EventType.PURCHASE,
                ClientType.MOBILE,
                {"revenue": 199.99, "items": 3, "product_id": "prod_789"},
                {
                    "prop_revenue": 199.99,
                    "prop_items": 3,
                    "prop_product_id": "prod_789",
                },
            ),
            (
                EventType.FEATURE_USED,
                ClientType.API,
                {"feature_name": "export_data", "custom": "value"},
                {"prop_feature_name": "export_data", "prop_custom": "value"},
            ),
        ],
    )
    def test_flatten_properties_with_different_event_types(
        self, event_type, client_type, properties, expected_props
    ):
        """flatten_properties adds prop_ prefix and preserves values for different event types."""
        event = UserEvent(
            user_id="user_123",
            event_type=event_type,
            timestamp=datetime(2023, 10, 5, 14, 48, 0, tzinfo=timezone.utc),
            session_id="sess_abc",
            client_type=client_type,
            properties=properties,
        )

        flattened = event.flatten_properties()

        # Check base fields present
        assert flattened["user_id"] == "user_123"
        assert flattened["event_type"] == event_type
        assert flattened["session_id"] == "sess_abc"
        assert flattened["client_type"] == client_type
        assert "properties" not in flattened

        # Check flattened properties
        for key, value in expected_props.items():
            assert flattened[key] == value

    def test_flatten_properties_empty_properties(self):
        """flatten_properties works with empty properties dict."""
        event = UserEvent(
            user_id="user_123",
            event_type=EventType.LOGIN,
            timestamp=datetime.now(timezone.utc),
            session_id="sess_abc",
            client_type=ClientType.WEB,
            properties={},
        )

        flattened = event.flatten_properties()

        assert flattened["user_id"] == "user_123"
        assert not any(k.startswith("prop_") for k in flattened.keys())

    def test_flatten_properties_timestamp_serialization(self):
        """flatten_properties converts timestamp to ISO8601 string."""
        event = UserEvent(
            user_id="user_123",
            event_type=EventType.PAGE_VIEW,
            timestamp=datetime(2023, 10, 5, 14, 48, 0, tzinfo=timezone.utc),
            session_id="sess_abc",
            client_type=ClientType.WEB,
        )

        flattened = event.flatten_properties()

        assert isinstance(flattened["timestamp"], str)
        assert "2023-10-05" in flattened["timestamp"]

        # Verify all required fields are present
        assert all(
            field in flattened
            for field in [
                "user_id",
                "event_type",
                "timestamp",
                "session_id",
                "client_type",
            ]
        )
