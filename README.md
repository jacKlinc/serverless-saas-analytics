# Serverless SaaS Analytics

## Overview
A serverless analytics platform for ingesting and processing user events in almost real-time. Built with AWS CDK, Lambda, API Gateway, Kinesis Firehose, and S3.

## Project Structure
This is a monorepo managed with `uv` workspaces.

```
serverless-saas-analytics
├── infra/                          # AWS CDK infrastructure (workspace member)
│   ├── app.py                      # CDK app entry point
│   ├── cdk.json                    # CDK configuration
│   ├── pyproject.toml
│   ├── cdk/
│   │   ├── __init__.py
│   │   └── api_stack.py            # API Gateway, Lambda, Firehose, S3 stack
│   ├── functions/
│   │   └── event_ingestion/        # Lambda handler for event validation and ingestion
│   │       ├── app.py
│   │       └── __init__.py
│   └── tests/
│       ├── unit/                   # Unit tests (local Lambda invocation)
│       ├── integration/            # Integration tests (deployed Lambda)
│       └── e2e/                    # End-to-end tests (API Gateway)
├── libs/
│   └── some_lib/                   # Reusable library
│       ├── src/
│       └── tests/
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
git clone https://github.com/yourusername/serverless-saas-analytics.git
cd serverless-saas-analytics
uv sync --all-extras
```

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

#### E2E Tests (deployed API)
Requires stack deployed to AWS.
```bash
cd infra
AWS_REGION=eu-west-2 uv run pytest tests/e2e -q
```

### Deploy to AWS
```bash
cd infra
uv run cdk deploy
```

See [infra/README.md](infra/README.md) for detailed infrastructure documentation.

## Architecture

**API Gateway** → **Lambda (event_ingestion)** → **Kinesis Firehose** → **S3**

1. Client sends event to API Gateway `/events` endpoint
2. Lambda validates event schema and structure
3. Firehose buffers and compresses events
4. S3 receives compressed JSON events in GZIP format

## Contributing
Contributions are welcome! Please open an issue or submit a pull request.

## License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.