from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Stack,
    Duration,
    aws_lambda as _lambda,
    aws_s3 as s3,
    aws_iam as iam,
    aws_kinesisfirehose as kinesis_firehose,
    aws_apigateway as apigateway,
)
from constructs import Construct

from .lambda_utils import create_lambda_code_with_shared_modules


class IngestionStack(Stack):
    """Stack for event ingestion: API Gateway, Lambda, and Kinesis Firehose."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        data_lake_bucket: s3.IBucket,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Lambda with bundled dependencies - preserve infra.functions structure
        event_ingestion_function = _lambda.Function(
            self,
            "EventIngestion",
            runtime=_lambda.Runtime.PYTHON_3_13,
            handler="app.lambda_handler",
            code=create_lambda_code_with_shared_modules("event_ingestion"),
            function_name=f"{self.stack_name}-event-ingestion",
            timeout=Duration.seconds(30),
            environment={
                "FIREHOSE_DELIVERY_STREAM_NAME": f"{self.stack_name}-analytics-data-firehose"
            },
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
            delivery_stream_name=f"{self.stack_name}-analytics-data-firehose",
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
            rest_api_name=f"{self.stack_name.lower()}-analytics-api",
            description="Analytics event ingestion API",
        )

        # Add request validator to API Gateway
        validator = apigateway.RequestValidator(
            self,
            "RequestValidator",
            rest_api=api,
            validate_request_body=True,
            validate_request_parameters=False,
        )

        # TODO: Auto-generate from UserEvent.model_json_schema() when CDK import issues resolved
        # Hardcoded schema matching infra.functions.common.schemas.UserEvent
        event_model = api.add_model(
            "EventModel",
            content_type="application/json",
            schema=apigateway.JsonSchema(
                schema=apigateway.JsonSchemaVersion.DRAFT4,
                title="UserEvent",
                type=apigateway.JsonSchemaType.OBJECT,
                required=[
                    "user_id",
                    "event_type",
                    "timestamp",
                    "session_id",
                    "client_type",
                ],
                properties={
                    "user_id": apigateway.JsonSchema(
                        type=apigateway.JsonSchemaType.STRING,
                        min_length=1,
                        max_length=100,
                    ),
                    "event_type": apigateway.JsonSchema(
                        type=apigateway.JsonSchemaType.STRING,
                        enum=[
                            "page_view",
                            "signup",
                            "login",
                            "product_view",
                            "add_to_cart",
                            "purchase",
                            "feature_used",
                            "session_start",
                            "session_end",
                        ],
                    ),
                    "timestamp": apigateway.JsonSchema(
                        type=apigateway.JsonSchemaType.STRING,
                        format="date-time",
                    ),
                    "session_id": apigateway.JsonSchema(
                        type=apigateway.JsonSchemaType.STRING,
                        min_length=1,
                        max_length=200,
                    ),
                    "client_type": apigateway.JsonSchema(
                        type=apigateway.JsonSchemaType.STRING,
                        enum=["web", "mobile", "api"],
                    ),
                    "properties": apigateway.JsonSchema(
                        type=apigateway.JsonSchemaType.OBJECT,
                    ),
                },
            ),
        )

        # Apply to endpoint
        events_resource = api.root.add_resource("events")
        events_resource.add_method(
            "POST",
            apigateway.LambdaIntegration(event_ingestion_function),
            request_validator=validator,
            request_models={"application/json": event_model},
        )

        # CloudFormation Outputs
        cdk.CfnOutput(
            self,
            "AnalyticsApiEndpoint",
            value=api.url,
            description="API Gateway endpoint for event ingestion",
        )

        # Store for cross-stack references
        self.api_endpoint = api.url
