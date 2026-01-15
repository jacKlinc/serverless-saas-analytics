import os
from pathlib import Path

from aws_cdk import Stack, aws_lambda as _lambda
from constructs import Construct


FUNCTIONS_DIR = Path(__file__).parents[1] / "functions"


class ApiStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Create a Lambda function for event ingestion
        event_ingestion_dir = str(FUNCTIONS_DIR / "event_ingestion")
        _lambda.Function(
            self,
            "EventIngestion",
            runtime=_lambda.Runtime.PYTHON_3_13,
            handler="app.lambda_handler",
            code=_lambda.Code.from_asset(event_ingestion_dir),
            function_name=f"{self.stack_name}-event_ingestion",
        )
