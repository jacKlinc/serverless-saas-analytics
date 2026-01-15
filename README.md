# Python Production Template

## Overview
This repository serves as a template for Python projects intended for production use. It incorporates best practices for Continuous Integration (CI) and Continuous Deployment (CD) using GitHub Actions, along with a structured approach to testing and code quality.

## Project Structure
This is a monorepo managed with `uv` workspaces, containing AWS CDK infrastructure and reusable libraries.

```
python-template
├── .github
│   └── workflows
│       ├── deploy-cdk.yml         # Deploy AWS CDK stack on main push
│       └── pr-integration-and-publish.yml  # Run tests & publish some-lib to GitHub Packages
├── infra/                          # AWS CDK infrastructure (workspace member)
│   ├── app.py
│   ├── cdk.json
│   ├── pyproject.toml
│   ├── cdk/
│   │   ├── __init__.py
│   │   └── cdk_stack.py
│   └── tests/
│       └── unit/
│           └── test_cdk_stack.py
├── libs/
│   └── some_lib/                   
│       ├── pyproject.toml
│       ├── README.md
│       ├── src/                    # src-layout package structure
│       │   ├── __init__.py
│       │   └── config.py
│       └── tests/
│           ├── unit/
│           │   └── test_example.py
│           └── integration/
│               └── test_integration_example.py
├── pyproject.toml                  # Root workspace configuration
├── uv.lock
├── .gitignore
├── LICENSE
└── README.md
```

## Getting Started

### Prerequisites
- Python 3.13 or higher
- [uv](https://docs.astral.sh/uv/) for package and workspace management
- AWS CDK (CLI and Python) for infrastructure deployment
- Node.js 24+ (for AWS CDK)

### Installation
1. Clone the repository:
   ```
   git clone https://github.com/yourusername/python-production-template.git
   cd python-production-template
   ```

2. Install dependencies using uv (installs all workspace members):
   ```
   uv sync --all-extras
   ```

### Running Tests


#### Use VS Code Debug
1. `uv venv`
2. Change Python interpreter to .venv
3. `uv sync --extra dev`
4. Run debug

#### Infra (CDK) Tests
```
cd infra
uv run pytest tests/unit
```

#### Library (some_lib) Tests
```
cd libs/some_lib
uv run pytest tests/unit
uv run pytest tests/integration
```

### Running the CDK Application
Deploy the stack to AWS:
```
cd infra
uv run cdk deploy
```

Synth without deploying:
```
cd infra
uv run cdk synth
```

### Publishing the Library
The `some_lib` library is automatically published to GitHub Packages on pull request merges via the `pr-integration-and-publish.yml` workflow. To publish manually from your local environment:

```
cd libs/some_lib
uv publish --repository-url https://pypi.pkg.github.com/YOUR_ORG \
  --username YOUR_USERNAME \
  --password YOUR_GITHUB_TOKEN
```

## CI/CD Workflows

### `pr-integration-and-publish.yml`
Runs on pull requests to `main`:
1. **Integration Tests**: Runs unit and integration tests for `libs/some_lib`
2. **Publish Package**: On success, publishes `some_lib` to GitHub Packages

### `deploy-cdk.yml`
Runs on push to `main`:
1. **Synth CDK Stack**: Validates the CDK infrastructure
2. **Deploy**: Deploys the AWS CDK stack with the latest infrastructure definition

Requires AWS credentials configured as repository secrets:
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`

## Contributing
Contributions are welcome! Please open an issue or submit a pull request for any enhancements or bug fixes.

## License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.