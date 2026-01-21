from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Stack,
    aws_lambda as _lambda,
    aws_s3 as s3,
    aws_iam as iam,
    aws_kinesisfirehose as kinesis_firehose,
    aws_apigateway as apigateway,
    aws_s3_notifications as s3_notifications,
    aws_glue as glue,
)
from constructs import Construct


FUNCTIONS_DIR = Path(__file__).parents[1] / "functions"


class ApiStack(Stack):
    # pylint: disable=too-few-public-methods
    """
    CDK stack for serverless SaaS analytics API.

    Creates:
    - S3 bucket for analytics data lake with raw/processed/errors prefixes
    - Lambda function for event ingestion with validation
    - Lambda function for data processing (raw → processed)
    - Kinesis Firehose delivery stream to S3
    - API Gateway endpoint for event ingestion
    """

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Create access logging bucket
        access_logs_bucket = s3.Bucket(
            self,
            "AnalyticsAccessLogsBucket",
            bucket_name=f"{self.stack_name.lower()}-access-logs",
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        )

        # Create an S3 bucket to store ingested analytics data
        destination_s3 = s3.Bucket(
            self,
            "AnalyticsDataLake",
            bucket_name=f"{self.stack_name.lower()}-analytics-data-lake",
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            versioned=False,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            server_access_logs_prefix="access-logs/",
            server_access_logs_bucket=access_logs_bucket,
        )

        # Add lifecycle policies
        destination_s3.add_lifecycle_rule(
            prefix="raw/",
            transitions=[
                s3.Transition(
                    storage_class=s3.StorageClass.GLACIER,
                    transition_after=cdk.Duration.days(90),
                )
            ],
            expiration=cdk.Duration.days(365),  # Delete after 1 year
        )

        destination_s3.add_lifecycle_rule(
            prefix="processed/",
            expiration=cdk.Duration.days(730),  # Delete after 2 years
        )

        destination_s3.add_lifecycle_rule(
            prefix="errors/",
            expiration=cdk.Duration.days(30),  # Delete after 30 days
        )

        cdk.Tags.of(destination_s3).add("purpose", "analytics-data-lake")

        # Create a Lambda function for event ingestion
        event_ingestion_dir = str(FUNCTIONS_DIR / "event_ingestion")
        event_ingestion_function = _lambda.Function(
            self,
            "EventIngestion",
            runtime=_lambda.Runtime.PYTHON_3_13,
            handler="app.lambda_handler",
            code=_lambda.Code.from_asset(event_ingestion_dir),
            function_name=f"{self.stack_name}-event_ingestion",
        )

        # Create a Lambda function for data processing
        data_processor_dir = str(FUNCTIONS_DIR / "data_processor")
        data_processor_function = _lambda.Function(
            self,
            "DataProcessor",
            runtime=_lambda.Runtime.PYTHON_3_13,
            handler="app.lambda_handler",
            code=_lambda.Code.from_asset(data_processor_dir),
            function_name=f"{self.stack_name}-data_processor",
            timeout=cdk.Duration.minutes(5),
            memory_size=512,
        )

        # Grant data processor read/write access to S3
        destination_s3.grant_read_write(data_processor_function)

        # Create an IAM role for Firehose to write to S3
        firehose_role = iam.Role(
            self,
            "FirehoseRole",
            assumed_by=iam.ServicePrincipal("firehose.amazonaws.com"),
        )
        firehose_role.add_to_policy(
            iam.PolicyStatement(
                actions=["s3:PutObject", "s3:GetObject", "s3:ListBucket"],
                resources=[destination_s3.bucket_arn, f"{destination_s3.bucket_arn}/*"],
            )
        )

        # Create a Kinesis Firehose delivery stream to S3 (raw prefix)
        date_prefix = "!{timestamp:yyyy}/!{timestamp:MM}/!{timestamp:dd}"
        kinesis_stream = kinesis_firehose.CfnDeliveryStream(
            self,
            "AnalyticsDataFirehose",
            delivery_stream_name=f"{self.stack_name}-analytics-data-firehose",
            s3_destination_configuration=kinesis_firehose.CfnDeliveryStream.S3DestinationConfigurationProperty(
                bucket_arn=destination_s3.bucket_arn,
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

        # Trigger data processor when Firehose writes to raw/ prefix
        destination_s3.add_event_notification(
            s3.EventType.OBJECT_CREATED,
            s3_notifications.LambdaDestination(data_processor_function),
            s3.NotificationKeyFilter(prefix="raw/"),
        )

        # Create Glue Database
        glue.CfnDatabase(
            self,
            "AnalyticsDatabase",
            catalog_id=self.account,
            database_input=glue.CfnDatabase.DatabaseInputProperty(
                name="analytics_db", description="Database for analytics events"
            ),
        )

        # Create IAM role for Glue Crawler
        glue_crawler_role = iam.Role(
            self,
            "GlueCrawlerRole",
            assumed_by=iam.ServicePrincipal("glue.amazonaws.com"),
        )

        # Grant Glue crawler read access to S3 processed/ prefix
        destination_s3.grant_read(glue_crawler_role, "processed/*")

        # Add policy for Glue crawler to read from S3
        glue_crawler_role.add_to_policy(
            iam.PolicyStatement(
                actions=["s3:GetObject", "s3:ListBucket"],
                resources=[destination_s3.bucket_arn, f"{destination_s3.bucket_arn}/*"],
            )
        )

        # Add policy for Glue crawler to write logs
        glue_crawler_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "logs:CreateLogGroup",
                    "logs:CreateLogStream",
                    "logs:PutLogEvents",
                ],
                resources=["arn:aws:logs:*:*:*"],
            )
        )

        # Add policy for Glue crawler to access Glue database and tables
        glue_crawler_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "glue:GetDatabase",
                    "glue:GetTable",
                    "glue:CreateTable",
                    "glue:UpdateTable",
                    "glue:CreatePartition",
                    "glue:UpdatePartition",
                    "glue:BatchCreatePartition",
                    "glue:BatchGetPartition",
                ],
                resources=[
                    f"arn:aws:glue:{self.region}:{self.account}:catalog",
                    f"arn:aws:glue:{self.region}:{self.account}:database/analytics_db",
                    f"arn:aws:glue:{self.region}:{self.account}:table/analytics_db/*",
                ],
            )
        )

        # Create Glue Crawler
        glue.CfnCrawler(
            self,
            "AnalyticsEventsCrawler",
            name="analytics-events-crawler",
            role=glue_crawler_role.role_arn,
            database_name="analytics_db",  # Use string directly instead of glue_database.database_name
            schedule=glue.CfnCrawler.ScheduleProperty(
                schedule_expression="cron(0 0 ? * MON *)"  # Every Monday at midnight UTC
            ),
            targets=glue.CfnCrawler.TargetsProperty(
                s3_targets=[
                    glue.CfnCrawler.S3TargetProperty(
                        path=f"s3://{destination_s3.bucket_name}/processed/",
                        exclusions=["**/*.gz"],  # Exclude gzip files
                    )
                ]
            ),
            table_prefix="events_",
            description="Crawler to discover and catalog analytics events schema",
            schema_change_policy=glue.CfnCrawler.SchemaChangePolicyProperty(
                update_behavior="UPDATE_IN_DATABASE", delete_behavior="LOG"
            ),
        )

        # Create API endpoint
        api = apigateway.RestApi(
            self,
            "AnalyticsApi",
            rest_api_name=f"{self.stack_name}-analytics-api",
            description="API for ingesting analytics events",
        )

        events_resource = api.root.add_resource("events")
        events_resource.add_method(
            "POST", apigateway.LambdaIntegration(event_ingestion_function)
        )

        cdk.CfnOutput(
            self,
            "AnalyticsApiEndpoint",
            value=api.url,
            description="API Gateway endpoint for event ingestion",
        )

        cdk.CfnOutput(
            self,
            "AnalyticsDataLakeBucket",
            value=destination_s3.bucket_name,
            description="S3 bucket for analytics data (raw/processed/errors prefixes)",
        )

        cdk.CfnOutput(
            self,
            "AccessLogsBucket",
            value=access_logs_bucket.bucket_name,
            description="S3 bucket for access logs audit trail",
        )

        cdk.CfnOutput(
            self,
            "GlueDatabaseName",
            value="analytics_db",
            description="Glue database for analytics data",
        )

        # Store for cross-stack references
        self.data_lake_bucket_name = destination_s3.bucket_name
        self.glue_database_name = "analytics_db"
