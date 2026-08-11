# Serverless SaaS Analytics

## Overview
A serverless analytics platform for ingesting, processing and querying user events in
almost real-time. Built with AWS CDK, Lambda, API Gateway, Kinesis Firehose, S3, Glue
and Athena.

See [docs/spec.md](docs/spec.md) for the full technical specification and roadmap.


[![Medium](https://img.shields.io/badge/medium-%2312100E.svg?&style=for-the-badge&logo=medium&logoColor=white&link=https://medium.com/@jack-harding/real-time-event-analytics-lessons-from-building-a-production-ready-aws-pipeline-f3811c3a93c6)](https://medium.com/@jack-harding/real-time-event-analytics-lessons-from-building-a-production-ready-aws-pipeline-f3811c3a93c6)


## Project Structure
This is a monorepo managed with `uv` workspaces.

```
serverless-saas-analytics
├── infra/                          # AWS CDK infrastructure (workspace member)
│   ├── app.py                      # CDK app entry point — wires the stacks together
│   ├── cdk.json                    # CDK configuration
│   ├── .template.env               # Template for the required environment variables
│   ├── pyproject.toml
│   ├── cdk/
│   │   ├── storage_stack.py        # S3 data lake, lifecycle rules, Glue database + crawler
│   │   ├── ingestion_stack.py      # API Gateway /events, ingestion Lambda, Firehose
│   │   ├── processing_stack.py     # Data processor Lambda (S3 raw/ trigger)
│   │   ├── query_stack.py          # Athena workgroup, API Gateway /query, query Lambda
│   │   ├── doc_stack.py            # Document upload bucket, SNS → SQS → parser Lambda, DLQ
│   │   └── lambda_utils.py         # Shared Lambda construct helpers
│   ├── functions/
│   │   ├── common/schemas.py       # Shared Pydantic event schemas
│   │   ├── event_ingestion/        # Validates events and writes to Firehose
│   │   ├── data_processor/         # Transforms raw/ objects into processed/
│   │   ├── docs_parser/            # Validates uploaded CSVs, bad files go to the DLQ
│   │   └── query_api/              # Runs Athena queries behind /query
│   ├── scripts/
│   │   └── generate_demo_data.py   # Generates demo events for local testing
│   └── tests/
│       ├── unit/                   # Unit tests (local Lambda invocation)
│       ├── integration/            # Integration tests (deployed Lambda)
│       └── e2e/                    # End-to-end tests (deployed API and pipelines)
├── libs/
│   └── some_lib/                   # Reusable library
├── src/serverless_analytics/       # Root package
├── data/                           # Sample/demo data
├── docs/spec.md                    # Technical specification
├── pyproject.toml                  # Root workspace configuration
├── uv.lock
└── README.md
```

## Getting Started

### Prerequisites
- Python 3.13 or higher
- [uv](https://docs.astral.sh/uv/) for workspace management
- AWS CDK CLI: `npm install -g aws-cdk`
- Node.js 24+
- AWS CLI configured with credentials

### Installation
```bash
git clone https://github.com/jacKlinc/serverless-saas-analytics.git
cd serverless-saas-analytics
uv sync --all-extras
```

### Configuration
The CDK app reads its target account and region from a `.env` file in `infra/`.

```bash
cp infra/.template.env infra/.env
```

Then fill in:

| Variable                | Description                                        |
| ----------------------- | -------------------------------------------------- |
| `AWS_ACCOUNT_ID`        | Account to deploy into                             |
| `AWS_REGION`            | Deployment region, e.g. `eu-west-2`                |
| `AWS_SECRET_KEY`        | Access key ID (if not using a configured profile)  |
| `AWS_SECRET_ACCESS_KEY` | Secret access key                                  |
| `API_ENDPOINT`          | Deployed ingestion API URL, used by the e2e tests  |

### Deploy to AWS
```bash
cd infra
uv run cdk deploy --all
```

Individual stacks can be deployed by name — dependencies are declared in `app.py`, so
`StorageStack` must exist before the others:

```bash
uv run cdk deploy StorageStack IngestionStack ProcessingStack QueryStack DocStack
```

See [infra/README.md](infra/README.md) for detailed infrastructure documentation.

### Running Tests

#### Unit Tests (local Lambda)
```bash
cd infra
uv run pytest tests/unit -q
```

#### Integration Tests (deployed Lambda)
```bash
cd infra
uv run pytest tests/integration -q
```

#### E2E Tests (deployed API and pipelines)
Requires the stacks deployed to AWS.
```bash
cd infra
AWS_REGION=eu-west-2 uv run pytest tests/e2e -q
```

## Usage

Send an event to the ingestion API:

```bash
curl -X POST "$API_ENDPOINT/events" \
  -H "Content-Type: application/json" \
  -d '{
        "user_id": "user-123",
        "event_type": "page_view",
        "timestamp": "2026-01-01T12:00:00Z",
        "session_id": "session-abc",
        "client_type": "web",
        "properties": {"page": "/pricing"}
      }'
```

Query processed events through the query API:

```bash
curl -X POST "$QUERY_ENDPOINT/query" \
  -H "Content-Type: application/json" \
  -d '{"query": "SELECT event_type, count(*) FROM events_processed GROUP BY 1"}'
```

## Architecture

### Event pipeline

```
Client
  → API Gateway (POST /events)
  → Lambda (event_ingestion)      validates the UserEvent schema
  → Kinesis Firehose              buffers and GZIPs, writes to s3://…/raw/
  → Lambda (data_processor)       triggered on raw/, writes to s3://…/processed/
  → Glue crawler                  catalogues processed/ into analytics_db, weekly
  → Athena ← Lambda (query_api) ← API Gateway (POST /query)
```

S3 prefixes are managed with lifecycle rules: `raw/` and `processed/` transition to
cheaper storage over time, and Firehose delivery failures land under `errors/`.

### Document pipeline

```
CSV upload to s3://…/uploads/*.csv
  → S3 event notification
  → SNS topic
  → SQS queue
  → Lambda (docs_parser)          checks for required CSV headers
```

Messages for CSVs that fail validation are retried once and then routed to a
dead-letter queue for inspection.

## Contributing
Contributions are welcome! Please open an issue or submit a pull request.

## License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
