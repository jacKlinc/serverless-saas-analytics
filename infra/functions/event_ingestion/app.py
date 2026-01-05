import asyncio

# from pydantic import BaseModel, Field
from dataclasses import dataclass


@dataclass
class EventType:
    """
    **Supported Event Types:**
    - `page_view` - User views a page
    - `signup` - New user registration
    - `login` - User authentication
    - `product_view` - Product detail page view
    - `add_to_cart` - Item added to cart
    - `purchase` - Completed transaction
    - `feature_used` - Specific feature interaction
    - `session_start` - New session begins
    - `session_end` - Session concludes
    """

    PAGE_VIEW: str = "page_view"
    SIGNUP: str = "signup"
    LOGIN: str = "login"
    PRODUCT_VIEW: str = "product_view"
    ADD_TO_CART: str = "add_to_cart"
    PURCHASE: str = "purchase"
    FEATURE_USED: str = "feature_used"
    SESSION_START: str = "session_start"
    SESSION_END: str = "session_end"


@dataclass
class UserEvent:
    user_id: str
    event_type: EventType
    timestamp: str
    properties: dict
    session_id: str
    client_type: str


test_event = {
    "user_id": "82412a01-9082-453e-a7c7-1473cb1a650b",
    "event_type": "page_view",
    "timestamp": "2023-10-05T14:48:00.000Z",
    "properties": {
        "page_url": "https://example.com/home",
        "product_id": "12345",
        "revenue": "19.99",
        "metadata": '{"referrer": "google.com", "campaign": "summer_sale"}',
    },
    "session_id": "b3c1f2e4-5d6a-4f7b-8c9d-0e1f2a3b4c5d",
    "client_type": "web",
}


async def main(event: dict, context):
    user_event = UserEvent(**event)
    print("Event received:", event)
    return {"statusCode": 200, "body": "Event ingested successfully"}


def lambda_handler(event, context):
    return asyncio.run(main(event, context))


if __name__ == "__main__":
    # Test the function with the sample event
    response = lambda_handler(test_event, None)
    print("Lambda response:", response)
