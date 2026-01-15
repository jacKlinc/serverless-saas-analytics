import asyncio

# from pydantic import BaseModel, Field
from dataclasses import dataclass

# TODO change me to enum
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


async def main(event: dict, context):
    try:
        user_event = UserEvent(**event)
    except TypeError as ex:
        print("Invalid event data:", ex)
        return {"statusCode": 400, "body": "Invalid event data"}

    print("Event received:", event)
    return {"statusCode": 200, "body": "Event ingested successfully"}


def lambda_handler(event, context):
    return asyncio.run(main(event, context))
