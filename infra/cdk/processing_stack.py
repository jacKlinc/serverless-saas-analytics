from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Stack,
    aws_lambda as _lambda,
    aws_s3 as s3,
    aws_s3_notifications as s3_notifications,
)
from constructs import Construct

from .lambda_utils import create_lambda_code_with_shared_modules


FUNCTIONS_DIR = Path(__file__).parents[1] / "functions"


class ProcessingStack(Stack):
    # pylint: disable=too-few-public-methods
    """Stack for data processing: Lambda function triggered by S3 events."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        data_lake_bucket_name: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Import the data lake bucket
        data_lake_bucket = s3.Bucket.from_bucket_name(
            self, "DataLakeBucket", bucket_name=data_lake_bucket_name
        )

        # Create a Lambda function for data processing with bundled dependencies
        data_processor_function = _lambda.Function(
            self,
            "DataProcessor",
            runtime=_lambda.Runtime.PYTHON_3_13,
            handler="app.lambda_handler",
            code=create_lambda_code_with_shared_modules("data_processor"),
            function_name=f"{self.stack_name}-data_processor",
            timeout=cdk.Duration.minutes(5),
            memory_size=512,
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
