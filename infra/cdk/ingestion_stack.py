from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Stack,
    aws_lambda as _lambda,
    aws_s3 as s3,
    aws_iam as iam,
    aws_kinesisfirehose as kinesis_firehose,
    aws_apigateway as apigateway,
)
from constructs import Construct


FUNCTIONS_DIR = Path(__file__).parents[1] / "functions"


class IngestionStack(Stack):
    # pylint: disable=too-few-public-methods
    """Stack for event ingestion: API Gateway, Lambda, and Kinesis Firehose."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        data_lake_bucket: s3.IBucket,
        environment: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment = environment
        env_prefix = environment.lower()

        # Tag all resources in this stack with environment
        cdk.Tags.of(self).add("Environment", environment)

        # Create a Lambda function for event ingestion
        event_ingestion_dir = str(FUNCTIONS_DIR / "event_ingestion")
        event_ingestion_function = _lambda.Function(
            self,
            "EventIngestion",
            runtime=_lambda.Runtime.PYTHON_3_13,
            handler="app.lambda_handler",
            code=_lambda.Code.from_asset(event_ingestion_dir),
            function_name=f"{env_prefix}-{self.stack_name.lower()}-event-ingestion",
            environment={"ENVIRONMENT": environment},
        )

        # Create an IAM role for Firehose to write to S3
        firehose_role = iam.Role(
            self,
            "FirehoseRole",
            assumed_by=iam.ServicePrincipal("firehose.amazonaws.com"),
        )
        firehose_role.add_to_policy(
            iam.PolicyStatement(
                actions=["s3:PutObject", "s3:GetObject", "s3:ListBucket"],
                resources=[
                    data_lake_bucket.bucket_arn,
                    f"{data_lake_bucket.bucket_arn}/*",
                ],
            )
        )

        # Create a Kinesis Firehose delivery stream to S3 (raw prefix)
        date_prefix = "!{timestamp:yyyy}/!{timestamp:MM}/!{timestamp:dd}"
        kinesis_stream = kinesis_firehose.CfnDeliveryStream(
            self,
            "AnalyticsDataFirehose",
            delivery_stream_name=f"{env_prefix}-{self.stack_name.lower()}-analytics-data-firehose",
            s3_destination_configuration=kinesis_firehose.CfnDeliveryStream.S3DestinationConfigurationProperty(
                bucket_arn=data_lake_bucket.bucket_arn,
                role_arn=firehose_role.role_arn,
                prefix=f"raw/{date_prefix}/!{{timestamp:HH}}/",
                error_output_prefix=f"errors/{date_prefix}/!{{firehose:error-output-type}}",
                buffering_hints=kinesis_firehose.CfnDeliveryStream.BufferingHintsProperty(
                    interval_in_seconds=60, size_in_m_bs=5
                ),
                compression_format="GZIP",
            ),
        )

        # Grant the Lambda function permissions to put records into the Firehose stream
        event_ingestion_function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["firehose:PutRecord"], resources=[kinesis_stream.attr_arn]
            )
        )

        # Create API endpoint
        api = apigateway.RestApi(
            self,
            "AnalyticsApi",
            rest_api_name=f"{env_prefix}-{self.stack_name.lower()}-analytics-api",
            description=f"API for ingesting analytics events ({environment})",
        )

        events_resource = api.root.add_resource("events")
        events_resource.add_method(
            "POST", apigateway.LambdaIntegration(event_ingestion_function)
        )

        # CloudFormation Outputs
        cdk.CfnOutput(
            self,
            "AnalyticsApiEndpoint",
            value=api.url,
            description=f"API Gateway endpoint for event ingestion ({environment})",
        )

        # Store for cross-stack references
        self.api_endpoint = api.url
