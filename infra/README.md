# Infra - AWS CDK Stack

## Overview
Infrastructure as Code for the serverless analytics platform using AWS CDK. Defines Lambda, API Gateway, Kinesis Firehose, and S3 resources.

## Architecture

```
Client
  ↓
API Gateway (/events POST)
  ↓
Lambda (event_ingestion)
  - Validates UserEvent schema
  - Extracts API Gateway event body
  ↓
Kinesis Firehose
  - Buffers events (60s or 5MB)
  - Compresses (GZIP)
  ↓
S3 (analytics-data-lake)
  - Stores compressed JSON objects
```

## Stack Components

### ApiStack
**File**: `cdk/api_stack.py`

Creates:
- **S3 Bucket**: `{stack-name}-analytics-data-lake` — stores all ingested events
- **Lambda Function**: `{stack-name}-event-ingestion` — validates and sends events
- **Kinesis Firehose**: `{stack-name}-analytics-data-firehose` — buffers and delivers to S3
- **API Gateway**: `{stack-name}-analytics-api` — exposes `/events` endpoint
- **IAM Roles**: 
  - Lambda execution role (read code, write to Firehose, logs)
  - Firehose role (write to S3)

#### Crawler

- The crawler is on a schedule for every 6 hours which makes things hard to test
- Below are queries for starting and checking if the crawler ran
```bash
aws glue start-crawler --name analytics-events-crawler --region eu-west-2
aws glue get-crawler --name analytics-events-crawler --region eu-west-2
```

#### Billing
```bash
aws ce get-cost-and-usage \
  --time-period Start=2025-01-01,End=2026-01-19 \
  --granularity MONTHLY \
  --metrics "UnblendedCost" \
  --group-by Type=DIMENSION,Key=SERVICE
```

### Metabase Stack

Running Metabase sometimes has DNS issues
```bash
# Start with Google DNS and host network mode
docker run -d \
  --name metabase \
  -p 3000:3000 \
  --dns 8.8.8.8 \
  --dns 8.8.4.4 \
  -e MB_DB_FILE=/metabase-data/metabase.db \
  -v ~/metabase-data:/metabase-data \
  metabase/metabase
```


## Event Schema

**POST** `/events`

```json
{
  "user_id": "string (required)",
  "event_type": "string (required) - one of: page_view, signup, login, product_view, add_to_cart, purchase, feature_used, session_start, session_end",
  "timestamp": "ISO8601 string (required)",
  "properties": "object (required) - custom event properties",
  "session_id": "string (required)",
  "client_type": "string (required) - e.g., web, mobile, api"
}
```

**Response** (Success):
```json
{
  "statusCode": 200,
  "body": "{\"message\": \"Event ingested successfully\"}"
}
```

**Response** (Invalid):
```json
{
  "statusCode": 400,
  "body": "{\"error\": \"Invalid event data\"}"
}
```

## Local Development

### Setup
```bash
cd infra
uv sync --all-extras
```

### Running Tests

#### Unit Tests (Lambda invoked locally)
```bash
uv run pytest tests/unit -q
```
- No AWS credentials required
- Mocks Firehose with `unittest.mock`
- Fast (< 1s)

#### Integration Tests (Lambda deployed in AWS)
```bash
AWS_REGION=eu-west-2 uv run pytest tests/integration -q
```
- Requires deployed stack
- Invokes actual Lambda function
- Calls real Firehose (creates S3 objects)

#### E2E Tests (API Gateway)
```bash
AWS_REGION=eu-west-2 uv run pytest tests/e2e -q
```
- Requires deployed stack
- Tests via HTTP POST to API endpoint
- Validates full data flow

### Debug in VS Code

1. Open test file (e.g., `tests/unit/functions/event_ingestion/test_app.py`)
2. Press F5 or go to Run → Start Debugging
3. Breakpoints work in Lambda handler and tests


## Deployment

### Prerequisites
- AWS credentials configured
- AWS CDK CLI: `npm install -g aws-cdk`
- Python 3.13+, uv

### Deploy
```bash
cd infra
uv run cdk deploy
```

On success, stack outputs include:
- **AnalyticsApiEndpoint**: Full URL to POST events
- **AnalyticsDataFirehose**: Firehose stream name
- **EventIngestionFunctionArn**: Lambda ARN

### Destroy
```bash
uv run cdk destroy
```

**Note**: S3 bucket and its contents are automatically deleted (`RemovalPolicy.DESTROY`).

## Environment Configuration

**File**: `.env` (optional)

```bash
AWS_REGION=eu-west-2
CDK_STACK_NAME=ApiStack
```

## Monitoring

### CloudWatch Logs
- Lambda logs: `/aws/lambda/{stack-name}-event-ingestion`
- Firehose delivery failures: Check S3 `error_output_path`

### S3 Data Lake
Events stored with prefix: `firehose/{timestamp}/`

### CloudFormation
Monitor stack updates in AWS Console or CLI:
```bash
aws cloudformation describe-stacks --stack-name ApiStack
```

## Troubleshooting

### "Firehose is unable to assume role"
**Cause**: Firehose role lacks S3 permissions.
**Fix**: Ensure `firehose_role.add_to_policy()` grants S3 actions before `cdk deploy`.

### "Lambda function not found" in e2e tests
**Cause**: Stack not deployed.
**Fix**: Run `uv run cdk deploy` first, or set `CDK_STACK_NAME` env var.

### "Invalid event data" when API returns 200
**Cause**: API Gateway wraps body in `event["body"]` string. Lambda handler must parse it.
**Fix**: Ensure `app.py` checks `if "body" in event and isinstance(event["body"], str)` and parses JSON.

## Project Structure

```
infra/
├── app.py                    # CDK app entry (creates ApiStack)
├── cdk.json                  # CDK context
├── pyproject.toml            # Python dependencies
├── cdk/
│   └── api_stack.py          # Stack definition
├── functions/
│   └── event_ingestion/      # Lambda handler
│       ├── app.py            # Lambda code
│       └── __init__.py
└── tests/
    ├── unit/                 # Local tests
    ├── integration/          # Deployed Lambda tests
    └── e2e/                  # API Gateway tests
        └── api/
            └── test_api.py
```

## Next Steps
- [ ] Add authentication (API key / Cognito)
- [ ] Add event schema validation (Pydantic models)
- [ ] Add data enrichment pipeline
- [ ] Add query API (read from S3 / Athena)
- [ ] Add monitoring dashboard
