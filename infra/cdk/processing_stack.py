from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Stack,
    aws_lambda as _lambda,
    aws_s3 as s3,
    aws_s3_notifications as s3_notifications,
)
from constructs import Construct


FUNCTIONS_DIR = Path(__file__).parents[1] / "functions"


class ProcessingStack(Stack):
    # pylint: disable=too-few-public-methods
    """Stack for data processing: Lambda function triggered by S3 events."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        data_lake_bucket_name: str,
        environment: str = "prod",
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment = environment
        env_prefix = environment.lower()

        # Tag all resources in this stack with environment
        cdk.Tags.of(self).add("Environment", environment)

        # Import the data lake bucket
        data_lake_bucket = s3.Bucket.from_bucket_name(
            self, "DataLakeBucket", bucket_name=data_lake_bucket_name
        )

        # Create a Lambda function for data processing
        data_processor_dir = str(FUNCTIONS_DIR / "data_processor")
        data_processor_function = _lambda.Function(
            self,
            "DataProcessor",
            runtime=_lambda.Runtime.PYTHON_3_13,
            handler="app.lambda_handler",
            code=_lambda.Code.from_asset(data_processor_dir),
            function_name=f"{env_prefix}-{self.stack_name.lower()}-data-processor",
            timeout=cdk.Duration.minutes(5),
            memory_size=512,
            environment={"ENVIRONMENT": environment},
        )

        # Grant data processor read/write access to S3
        data_lake_bucket.grant_read_write(data_processor_function)

        # Trigger data processor when Firehose writes to raw/ prefix
        data_lake_bucket.add_event_notification(
            s3.EventType.OBJECT_CREATED,
            s3_notifications.LambdaDestination(data_processor_function),
            s3.NotificationKeyFilter(prefix="raw/"),
        )

        # Store for cross-stack references
        self.data_processor_function = data_processor_function
