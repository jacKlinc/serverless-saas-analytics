"""Shared utilities for Lambda function configuration."""

from pathlib import Path

from aws_cdk import aws_lambda as _lambda, BundlingOptions


INFRA_DIR = Path(__file__).parents[1]

# TODO refactor: import from common layer
def create_lambda_code_with_shared_modules(
    function_name: str, requirements_file: str = "requirements.txt"
) -> _lambda.Code:
    """Create Lambda code asset with bundled dependencies and shared modules.
    
    Preserves infra.functions.common structure for imports like:
    from infra.functions.common.schemas import UserEvent
    
    This ensures that:
    1. Lambda runtime can import using the same paths as unit tests
    2. Dependencies are bundled from requirements.txt (if exists)
    3. Common modules are available to all Lambda functions
    
    Args:
        function_name: Name of the Lambda function directory (e.g., 'event_ingestion', 'data_processor')
        requirements_file: Name of requirements file in function directory (default: 'requirements.txt')
    
    Returns:
        Lambda code asset with bundled dependencies and shared modules
    
    Example:
        >>> code = create_lambda_code_with_shared_modules("event_ingestion")
        >>> lambda_fn = _lambda.Function(self, "MyFunction", code=code, ...)
    """
    return _lambda.Code.from_asset(
        str(INFRA_DIR),
        bundling=BundlingOptions(
            image=_lambda.Runtime.PYTHON_3_13.bundling_image,
            command=[
                "bash",
                "-c",
                " && ".join(
                    [
                        # Install dependencies if requirements.txt exists
                        f"[ -f functions/{function_name}/{requirements_file} ] && pip install -r functions/{function_name}/{requirements_file} -t /asset-output || true",
                        # Copy entire infra.functions structure
                        "mkdir -p /asset-output/infra",
                        "cp -r functions /asset-output/infra/",
                        # Add __init__.py files for proper package structure
                        "touch /asset-output/infra/__init__.py",
                        "touch /asset-output/infra/functions/__init__.py",
                        # Copy app.py to root for Lambda handler
                        f"cp /asset-output/infra/functions/{function_name}/app.py /asset-output/",
                    ]
                ),
            ],
        ),
    )
