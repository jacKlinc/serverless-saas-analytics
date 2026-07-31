# Infra - AWS CDK Stacks

## Overview
Infrastructure as Code for the serverless analytics platform using AWS CDK. The app is
split into five stacks defined in [app.py](app.py): storage, ingestion, processing,
query, and document processing.

## Architecture

### Event pipeline

```
Client
  ↓
API Gateway (POST /events)
  - Request validator rejects bodies that don't match the UserEvent model
  ↓
Lambda (event_ingestion)
  - Validates UserEvent schema
  - Extracts API Gateway event body
  ↓
Kinesis Firehose
  - Buffers events (60s or 5MB)
  - Compresses (GZIP)
  ↓
S3 raw/{yyyy}/{MM}/{dd}/{HH}/
  ↓
Lambda (data_processor)
  - Triggered on object creation under raw/
  - Decompresses NDJSON, validates and flattens each event
  ↓
S3 processed/
  ↓
Glue crawler (analytics-events-crawler) → analytics_db, tables prefixed events_
  ↓
Athena ← Lambda (query_api) ← API Gateway (POST /query)
```

Firehose delivery failures are written to `errors/{yyyy}/{MM}/{dd}/{error-type}`.

### Document pipeline

```
CSV uploaded to s3://{DocumentBucket}/uploads/*.csv
  ↓
S3 event notification (OBJECT_CREATED_PUT, prefix uploads, suffix .csv)
  ↓
SNS topic (raw message delivery)
  ↓
SQS queue (30s visibility timeout)
  ↓
Lambda (docs_parser)
  - Checks each CSV for the required headers: id, name, value
  - Raises on a missing header, so the message is retried once then dead-lettered
  ↓
Dead-letter queue (1 day retention) for files that failed validation
```

## Stack Components

### StorageStack
**File**: [cdk/storage_stack.py](cdk/storage_stack.py)

Creates:
- **S3 Bucket**: `{stack-name}-analytics-data-lake` — holds the `raw/`, `processed/` and
  `errors/` prefixes, S3-managed encryption, public access blocked
- **S3 Bucket**: `{stack-name}-access-logs` — server access log audit trail
- **Lifecycle rules**: `raw/` → Glacier after 90 days and deleted after 1 year;
  `processed/` deleted after 2 years; `errors/` deleted after 30 days
- **Glue Database**: `analytics_db`
- **Glue Crawler**: `analytics-events-crawler` — crawls `processed/`, table prefix `events_`
- **IAM Role**: Glue crawler role (read `processed/`, write logs, manage Glue tables)

Outputs: `AnalyticsDataLakeBucket`, `AccessLogsBucket`, `GlueDatabaseName`.

### IngestionStack
**File**: [cdk/ingestion_stack.py](cdk/ingestion_stack.py)

Creates:
- **Lambda Function**: `{stack-name}-event-ingestion` — validates and sends events
- **Kinesis Firehose**: `{stack-name}-analytics-data-firehose` — buffers and delivers to S3
- **API Gateway**: `{stack-name}-analytics-api` — exposes `/events`, with a request
  validator backed by a JSON schema model mirroring `functions/common/schemas.py`
- **IAM Roles**:
  - Lambda execution role (read code, write to Firehose, logs)
  - Firehose role (write to S3)

Outputs: `AnalyticsApiEndpoint`.

### ProcessingStack
**File**: [cdk/processing_stack.py](cdk/processing_stack.py)

Creates:
- **Lambda Function**: `{stack-name}-data_processor` — 5 min timeout, 512 MB, read/write
  on the data lake, triggered by object creation under `raw/`

### QueryStack
**File**: [cdk/query_stack.py](cdk/query_stack.py)

Creates:
- **S3 Bucket**: `{stack-name}-athena-results` — query results, expired after 7 days
- **Lambda Function**: `{stack-name}-query-api` — runs Athena queries against `analytics_db`
- **API Gateway**: `{stack-name}-query-api` — exposes `/query`
- **Athena Workgroup**: `{stack-name}-metabase-workgroup` — SSE-S3 results for Metabase

Outputs: `QueryApiEndpoint`, `AthenaResultsBucket`, `AthenaWorkgroup`, `AthenaDatabase`.

### DocStack
**File**: [cdk/doc_stack.py](cdk/doc_stack.py)

Creates:
- **S3 Bucket**: versioned document bucket, public access blocked
- **SNS Topic** + **SQS Queue** with a **dead-letter queue** (max receive count 1)
- **Lambda Function**: `{stack-name}-doc-processor` — SQS event source, validates CSV headers

Note: resources in this stack are not yet prefixed with the stack name.

#### Crawler

- The crawler runs on `cron(0 0 ? * MON *)` — every Monday at midnight UTC — so it needs
  to be started manually when testing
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


## APIs

### Event ingestion

**POST** `/events`

```json
{
  "user_id": "string (required)",
  "event_type": "string (required) - one of: page_view, signup, login, product_view, add_to_cart, purchase, feature_used, session_start, session_end",
  "timestamp": "ISO8601 string (required) - must not be in the future",
  "properties": "object (optional) - validated per event_type where a schema exists",
  "session_id": "string (required)",
  "client_type": "string (required) - one of: web, mobile, api"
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

### Query

**POST** `/query`

```json
{
  "query": "SELECT event_type, count(*) FROM events_processed GROUP BY 1"
}
```

Returns `{"message": ..., "results": {"columns": [...], "data": [...]}, "row_count": N}`.
A missing `query` key returns a 400.

## Local Development

### Setup
```bash
cd infra
uv sync --all-extras
cp .template.env .env   # then fill in AWS_ACCOUNT_ID, AWS_REGION, API_ENDPOINT
```

`app.py` loads `.env` to resolve the CDK environment, so `AWS_ACCOUNT_ID` and
`AWS_REGION` must be set before any `cdk` command.

### Running Tests

#### Unit Tests (Lambda invoked locally)
```bash
uv run pytest tests/unit -q
```
- No AWS credentials required
- Mocks AWS clients with `unittest.mock`
- Fast (< 1s)

#### Integration Tests (Lambda deployed in AWS)
```bash
AWS_REGION=eu-west-2 uv run pytest tests/integration -q
```
- Requires deployed stacks
- Invokes actual Lambda functions
- Calls real Firehose/S3 (creates objects)

#### E2E Tests (deployed APIs and pipelines)
```bash
AWS_REGION=eu-west-2 uv run pytest tests/e2e -q
```
- Requires deployed stacks
- `tests/e2e/api/` tests via HTTP POST to the ingestion endpoint
- `tests/e2e/test_doc_pipeline.py` uploads a CSV and asserts on the DLQ behaviour

### Generate demo data
```bash
uv run python scripts/generate_demo_data.py
```

### Debug in VS Code

1. Open test file (e.g., `tests/unit/functions/event_ingestion/test_app.py`)
2. Press F5 or go to Run → Start Debugging
3. Breakpoints work in Lambda handler and tests


## Deployment

### Prerequisites
- AWS credentials configured
- AWS CDK CLI: `npm install -g aws-cdk`
- Python 3.13+, uv
- `.env` populated (see Setup)

### Deploy
```bash
cd infra
uv run cdk deploy --all
```

Stacks can also be deployed individually. `IngestionStack`, `ProcessingStack` and
`QueryStack` all depend on `StorageStack`, so it must be deployed first. `DocStack` is
independent.

```bash
uv run cdk deploy StorageStack
uv run cdk deploy IngestionStack ProcessingStack QueryStack
uv run cdk deploy DocStack
```

### Destroy
```bash
uv run cdk destroy --all
```

**Note**: The data lake, access log and Athena results buckets are deleted along with
their contents (`RemovalPolicy.DESTROY` + `auto_delete_objects`).

## Monitoring

### CloudWatch Logs
- `/aws/lambda/{stack-name}-event-ingestion`
- `/aws/lambda/{stack-name}-data_processor`
- `/aws/lambda/{stack-name}-query-api`
- `/aws/lambda/{stack-name}-doc-processor`
- Firehose delivery failures: check the S3 `errors/` prefix

### S3 Data Lake
- `raw/{yyyy}/{MM}/{dd}/{HH}/` — GZIP NDJSON straight from Firehose
- `processed/` — flattened, validated events for Athena
- `errors/` — Firehose delivery failures
- `access-logs/` — server access logs

### CloudFormation
```bash
aws cloudformation describe-stacks --stack-name StorageStack
```

## Troubleshooting

### "Firehose is unable to assume role"
**Cause**: Firehose role lacks S3 permissions.
**Fix**: Ensure `firehose_role.add_to_policy()` grants S3 actions before `cdk deploy`.

### "Lambda function not found" in e2e tests
**Cause**: Stack not deployed.
**Fix**: Run `uv run cdk deploy --all` first, or set `CDK_STACK_NAME` env var.

### "Invalid event data" when API returns 200
**Cause**: API Gateway wraps body in `event["body"]` string. Lambda handler must parse it.
**Fix**: Ensure `app.py` checks `if "body" in event and isinstance(event["body"], str)` and parses JSON.

### Athena query returns no tables
**Cause**: The Glue crawler only runs weekly, so a freshly deployed stack has an empty catalog.
**Fix**: Start it manually with `aws glue start-crawler --name analytics-events-crawler`.

### Uploaded CSV disappears with no processed output
**Cause**: Missing one of the required headers (`id`, `name`, `value`), so `docs_parser` raises
and the message is dead-lettered after one retry.
**Fix**: Inspect the DLQ for the failed message and correct the file's headers.

## Project Structure

```
infra/
├── app.py                    # CDK app entry — instantiates the five stacks
├── cdk.json                  # CDK context
├── .template.env             # Template for the required environment variables
├── pyproject.toml            # Python dependencies
├── cdk/
│   ├── storage_stack.py      # S3, Glue database + crawler
│   ├── ingestion_stack.py    # API Gateway /events, Lambda, Firehose
│   ├── processing_stack.py   # Data processor Lambda
│   ├── query_stack.py        # Athena, API Gateway /query
│   ├── doc_stack.py          # Document bucket, SNS/SQS, parser Lambda, DLQ
│   └── lambda_utils.py       # Bundles shared modules into Lambda assets
├── functions/
│   ├── common/schemas.py     # Shared Pydantic event schemas
│   ├── event_ingestion/
│   ├── data_processor/
│   ├── docs_parser/
│   └── query_api/
├── scripts/
│   └── generate_demo_data.py
└── tests/
    ├── unit/                 # Local tests
    ├── integration/          # Deployed Lambda tests
    └── e2e/                  # Deployed API and pipeline tests
        ├── api/test_api.py
        └── test_doc_pipeline.py
```

## Next Steps
- [ ] Add authentication (API key / Cognito)
- [x] Add event schema validation (Pydantic models)
- [ ] Add data enrichment pipeline
- [x] Add query API (read from S3 / Athena)
- [ ] Add monitoring dashboard
- [ ] Name DocStack resources after the stack
- [ ] Scope the query API's Athena IAM policy (currently `resources=["*"]`)
