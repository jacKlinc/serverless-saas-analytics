import csv
import json
from datetime import datetime, timedelta
import random
from pathlib import Path

# Configuration
NUM_USERS = 2
NUM_DAYS = 5
OUTPUT_FILE = "data/demo_events.json"
S3_BUCKET = "apistack-analytics-data-lake"  # Set to None to skip S3 upload
# S3_BUCKET = None

# Event types with realistic distributions
EVENT_TYPES = {
    "page_view": 0.50,  # 50% of events
    "feature_used": 0.20,  # 20%
    "product_view": 0.15,  # 15%
    "add_to_cart": 0.08,  # 8%
    "purchase": 0.03,  # 3%
    "signup": 0.02,  # 2%
    "login": 0.02,  # 2%
}

PAGES = ["/dashboard", "/products", "/settings", "/billing", "/reports", "/team"]
PRODUCTS = ["product_a", "product_b", "product_c", "product_d"]
CLIENT_TYPES = ["web", "mobile", "api"]


def generate_user_sessions(num_users=100, days=30):
    """Generate realistic user sessions over multiple days."""
    events = []

    for user_idx in range(num_users):
        user_id = f"user_{user_idx:04d}"

        # Each user has 1-10 sessions over the time period
        num_sessions = random.randint(1, 10)
        for session_idx in range(num_sessions):
            # Random day in the past 30 days
            days_ago = random.randint(0, days)
            session_date = datetime.now() - timedelta(days=days_ago)

            # Random hour (business hours weighted)
            hour = random.choices(
                range(24),
                weights=[
                    1,
                    1,
                    1,
                    1,
                    1,
                    2,
                    3,
                    5,
                    8,
                    10,
                    12,
                    10,
                    8,
                    6,
                    8,
                    10,
                    9,
                    7,
                    5,
                    3,
                    2,
                    1,
                    1,
                    1,
                ],
            )[0]

            session_start = session_date.replace(
                hour=hour, minute=random.randint(0, 59), second=random.randint(0, 59)
            )

            session_id = f"sess_{user_id}_{session_idx}"
            client_type = random.choice(CLIENT_TYPES)

            # Generate 5-20 events per session
            num_events = random.randint(5, 20)

            for _ in range(num_events):
                # Events spread over 5-60 minutes
                event_time = session_start + timedelta(
                    minutes=random.randint(0, 60), seconds=random.randint(0, 59)
                )

                # Choose event type based on distribution
                event_type = random.choices(
                    list(EVENT_TYPES.keys()), weights=list(EVENT_TYPES.values())
                )[0]

                # Generate realistic properties per event type
                properties = generate_properties(event_type)

                event = {
                    "user_id": user_id,
                    "event_type": event_type,
                    "timestamp": event_time.isoformat() + "Z",
                    "session_id": session_id,
                    "client_type": client_type,
                    "properties": properties,
                }

                events.append(event)

    return sorted(events, key=lambda e: e["timestamp"])


def generate_properties(event_type):
    """Generate realistic properties for each event type."""
    base_props = {
        "user_agent": random.choice(
            [
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
                "Mozilla/5.0 (iPhone; CPU iPhone OS 14_0)",
            ]
        ),
        "ip_address": f"{random.randint(1, 255)}.{random.randint(1, 255)}.{random.randint(1, 255)}.{random.randint(1, 255)}",
    }

    if event_type == "page_view":
        base_props.update(
            {
                "page_url": random.choice(PAGES),
                "referrer": random.choice(["/", "/products", "https://google.com"]),
                "duration_seconds": random.randint(10, 300),
            }
        )

    elif event_type == "product_view":
        base_props.update(
            {
                "product_id": random.choice(PRODUCTS),
                "product_name": f"Product {random.choice(['A', 'B', 'C'])}",
                "price": round(random.uniform(10, 500), 2),
            }
        )

    elif event_type == "add_to_cart":
        base_props.update(
            {
                "product_id": random.choice(PRODUCTS),
                "quantity": random.randint(1, 5),
                "price": round(random.uniform(10, 500), 2),
            }
        )

    elif event_type == "purchase":
        num_items = random.randint(1, 3)
        base_props.update(
            {
                "revenue": round(random.uniform(20, 1000), 2),
                "items": num_items,
                "payment_method": random.choice(["credit_card", "paypal", "stripe"]),
            }
        )

    elif event_type == "signup":
        base_props.update(
            {
                "plan_type": random.choice(["free", "starter", "pro", "enterprise"]),
                "referral_source": random.choice(
                    ["organic", "paid", "referral", "direct"]
                ),
            }
        )

    elif event_type == "feature_used":
        base_props.update(
            {
                "feature_name": random.choice(
                    [
                        "export_data",
                        "create_report",
                        "invite_team",
                        "schedule_task",
                        "api_integration",
                    ]
                ),
            }
        )

    return base_props


def flatten_event(event):
    """Flatten an event by moving properties to top-level fields with prop_ prefix."""
    flattened_event = {
        "user_id": event["user_id"],
        "event_type": event["event_type"],
        "timestamp": event["timestamp"],
        "session_id": event["session_id"],
        "client_type": event["client_type"],
    }
    
    # Add all properties as top-level fields with prop_ prefix
    for key, value in event["properties"].items():
        flattened_event[f"prop_{key}"] = value
    
    return flattened_event


def write_to_json(events, output_path="demo_events.json"):
    """Write all events to a JSON file as an array with flattened properties."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Flatten properties to top level
    flattened_events = [flatten_event(event) for event in events]

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(flattened_events, f, indent=2)

    print(f"✓ Wrote {len(events):,} events to {output_path}")
    return output_path


def write_to_s3_partitioned(events, bucket_name):
    """Write events directly to S3 as partitioned NDJSON with flattened properties."""
    import boto3

    s3 = boto3.client("s3")

    # Group by partition
    events_by_partition = {}
    for event in events:
        # Flatten properties to top level
        flattened_event = flatten_event(event)

        dt = datetime.fromisoformat(event["timestamp"].replace("Z", ""))
        partition = f"processed/{dt.year}/{dt.month:02d}/{dt.day:02d}/{dt.hour:02d}"

        if partition not in events_by_partition:
            events_by_partition[partition] = []

        events_by_partition[partition].append(flattened_event)

    # Upload to S3
    for partition, partition_events in events_by_partition.items():
        s3_key = f"{partition}/events_{len(partition_events)}.json"
        ndjson_data = "\n".join(json.dumps(e) for e in partition_events)

        s3.put_object(
            Bucket=bucket_name,
            Key=s3_key,
            Body=ndjson_data.encode("utf-8"),
            ContentType="application/x-ndjson",
        )
        print(
            f"✓ Uploaded {len(partition_events)} events to s3://{bucket_name}/{s3_key}"
        )

    print(f"\n✓ Uploaded all data to s3://{bucket_name}/processed/")


if __name__ == "__main__":
    print(f"Generating events for {NUM_USERS} users over {NUM_DAYS} days...")
    events = generate_user_sessions(num_users=NUM_USERS, days=NUM_DAYS)
    print(f"✓ Generated {len(events):,} events\n")

    # Write to JSON file for local use
    print(f"Writing to {OUTPUT_FILE}...")
    write_to_json(events, OUTPUT_FILE)

    # Upload directly to S3 with flattened properties
    if S3_BUCKET:
        print(f"\nUploading to S3 bucket: {S3_BUCKET}...")
        write_to_s3_partitioned(events, S3_BUCKET)
        print("\n✓ Done! Run Glue crawler to catalog the data:")
        print("  aws glue start-crawler --name analytics-events-crawler")
    else:
        print("\n✓ Done! JSON file saved locally.")
