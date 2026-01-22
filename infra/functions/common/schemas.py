from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any

from pydantic import BaseModel, Field, field_validator, ConfigDict

# pylint: disable=too-few-public-methods


class EventType(str, Enum):
    """Allowed event types."""

    PAGE_VIEW = "page_view"
    SIGNUP = "signup"
    LOGIN = "login"
    PRODUCT_VIEW = "product_view"
    ADD_TO_CART = "add_to_cart"
    PURCHASE = "purchase"
    FEATURE_USED = "feature_used"
    SESSION_START = "session_start"
    SESSION_END = "session_end"


class ClientType(str, Enum):
    """Allowed client types."""

    WEB = "web"
    MOBILE = "mobile"
    API = "api"


class BaseProperties(BaseModel):
    """Base properties common to all events."""

    model_config = ConfigDict(extra="allow")  # Allow additional fields

    user_agent: Optional[str] = Field(None, max_length=500)
    ip_address: Optional[str] = Field(
        None, pattern=r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$"
    )


class PageViewProperties(BaseProperties):
    """Properties specific to page_view events."""

    page: str = Field(..., max_length=2048)
    referrer: Optional[str] = Field(None, max_length=2048)
    duration_seconds: Optional[int] = Field(None, ge=0, le=86400)  # Max 24 hours


class ProductViewProperties(BaseProperties):
    """Properties for product_view events."""

    product_id: str = Field(..., min_length=1, max_length=100)
    product_name: Optional[str] = Field(None, max_length=200)
    price: Optional[float] = Field(None, ge=0)


class PurchaseProperties(BaseProperties):
    """Properties for purchase events."""

    revenue: float = Field(..., ge=0)
    items: Optional[int] = Field(None, ge=1)
    payment_method: Optional[str] = Field(None, max_length=50)
    product_id: Optional[str] = Field(None, max_length=100)


class SignupProperties(BaseProperties):
    """Properties for signup events."""

    plan_type: Optional[str] = Field(None, max_length=50)
    referral_source: Optional[str] = Field(None, max_length=100)


class FeatureUsedProperties(BaseProperties):
    """Properties for feature_used events."""

    feature_name: str = Field(..., min_length=1, max_length=100)


class UserEvent(BaseModel):
    """
    Main event schema with strict validation.

    Example:
        {
            "user_id": "user_12345",
            "event_type": "page_view",
            "timestamp": "2026-01-22T14:30:00Z",
            "session_id": "sess_abc123",
            "client_type": "web",
            "properties": {
                "page": "/dashboard",
                "referrer": "https://google.com"
            }
        }
    """

    model_config = ConfigDict(str_strip_whitespace=True, use_enum_values=True)

    user_id: str = Field(..., min_length=1, max_length=100)
    event_type: EventType
    timestamp: datetime  # Pydantic auto-parses ISO8601
    session_id: str = Field(..., min_length=1, max_length=200)
    client_type: ClientType
    properties: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("timestamp")
    @classmethod
    def validate_timestamp(cls, v: datetime) -> datetime:
        """Ensure timestamp is not in the future."""
        now = datetime.now(v.tzinfo) if v.tzinfo else datetime.now()
        if v > now:
            raise ValueError("Timestamp cannot be in the future")
        return v

    @field_validator("properties")
    @classmethod
    def validate_properties(cls, v: Dict[str, Any], info) -> Dict[str, Any]:
        """Validate properties based on event_type."""
        event_type = info.data.get("event_type")

        if not event_type:
            return v

        # Map event types to their property schemas
        property_schemas = {
            EventType.PAGE_VIEW: PageViewProperties,
            EventType.PRODUCT_VIEW: ProductViewProperties,
            EventType.PURCHASE: PurchaseProperties,
            EventType.SIGNUP: SignupProperties,
            EventType.FEATURE_USED: FeatureUsedProperties,
        }

        # Validate properties if schema exists
        if event_type in property_schemas:
            try:
                property_schemas[event_type](**v)
            except Exception as e:
                raise ValueError(
                    f"Invalid properties for {event_type}: {str(e)}"
                ) from e

        return v

    def flatten_properties(self) -> Dict[str, Any]:
        """Flatten properties for Athena compatibility."""
        return {
            "user_id": self.user_id,
            "event_type": self.event_type,
            "timestamp": self.timestamp.isoformat(),
            "session_id": self.session_id,
            "client_type": self.client_type,
            **{f"prop_{k}": v for k, v in self.properties.items()},
        }


class EventBatch(BaseModel):
    """Batch of events (for future bulk ingestion)."""

    events: list[UserEvent] = Field(..., min_length=1, max_length=1000)
