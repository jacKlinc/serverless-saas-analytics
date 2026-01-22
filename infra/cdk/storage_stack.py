import aws_cdk as cdk
from aws_cdk import (
    Stack,
    aws_s3 as s3,
    aws_iam as iam,
    aws_glue as glue,
)
from constructs import Construct


class StorageStack(Stack):
    # pylint: disable=too-few-public-methods
    """Stack for storage infrastructure: S3 buckets, Glue Database and Crawler."""

    def __init__(
        self, scope: Construct, construct_id: str, environment: str, **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment = environment
        env_prefix = environment.lower()

        # Create access logging bucket
        self.access_logs_bucket = s3.Bucket(
            self,
            "AnalyticsAccessLogsBucket",
            bucket_name=f"{env_prefix}-{self.stack_name.lower()}-access-logs",
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        )

        # Create an S3 bucket to store ingested analytics data
        self.data_lake_bucket = s3.Bucket(
            self,
            "AnalyticsDataLake",
            bucket_name=f"{env_prefix}-{self.stack_name.lower()}-analytics-data-lake",
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            versioned=False,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            server_access_logs_prefix="access-logs/",
            server_access_logs_bucket=self.access_logs_bucket,
        )

        # Add lifecycle policies
        self.data_lake_bucket.add_lifecycle_rule(
            prefix="raw/",
            transitions=[
                s3.Transition(
                    storage_class=s3.StorageClass.GLACIER,
                    transition_after=cdk.Duration.days(90),
                )
            ],
            expiration=cdk.Duration.days(365),  # Delete after 1 year
        )

        self.data_lake_bucket.add_lifecycle_rule(
            prefix="processed/",
            expiration=cdk.Duration.days(730),  # Delete after 2 years
        )

        self.data_lake_bucket.add_lifecycle_rule(
            prefix="errors/",
            expiration=cdk.Duration.days(30),  # Delete after 30 days
        )

        cdk.Tags.of(self.data_lake_bucket).add("purpose", "analytics-data-lake")

        # Create Glue Database
        glue.CfnDatabase(
            self,
            "AnalyticsDatabase",
            catalog_id=self.account,
            database_input=glue.CfnDatabase.DatabaseInputProperty(
                name=f"{env_prefix}_analytics_db",
                description=f"Database for analytics events ({environment})",
            ),
        )

        # Create IAM role for Glue Crawler
        glue_crawler_role = iam.Role(
            self,
            "GlueCrawlerRole",
            assumed_by=iam.ServicePrincipal("glue.amazonaws.com"),
        )

        # Grant Glue crawler read access to S3 processed/ prefix
        self.data_lake_bucket.grant_read(glue_crawler_role, "processed/*")

        # Add policy for Glue crawler to read from S3
        glue_crawler_role.add_to_policy(
            iam.PolicyStatement(
                actions=["s3:GetObject", "s3:ListBucket"],
                resources=[
                    self.data_lake_bucket.bucket_arn,
                    f"{self.data_lake_bucket.bucket_arn}/*",
                ],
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
                    f"arn:aws:glue:{self.region}:{self.account}:database/{env_prefix}_analytics_db",
                    f"arn:aws:glue:{self.region}:{self.account}:table/{env_prefix}_analytics_db/*",
                ],
            )
        )

        # Create Glue Crawler
        glue.CfnCrawler(
            self,
            "AnalyticsEventsCrawler",
            name=f"{env_prefix}-analytics-events-crawler",
            role=glue_crawler_role.role_arn,
            database_name=f"{env_prefix}_analytics_db",
            schedule=glue.CfnCrawler.ScheduleProperty(
                schedule_expression="cron(0 0 ? * MON *)"  # Every Monday at midnight UTC
            ),
            targets=glue.CfnCrawler.TargetsProperty(
                s3_targets=[
                    glue.CfnCrawler.S3TargetProperty(
                        path=f"s3://{self.data_lake_bucket.bucket_name}/processed/",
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

        # CloudFormation Outputs
        cdk.CfnOutput(
            self,
            "AnalyticsDataLakeBucket",
            value=self.data_lake_bucket.bucket_name,
            description="S3 bucket for analytics data (raw/processed/errors prefixes)",
        )

        cdk.CfnOutput(
            self,
            "AccessLogsBucket",
            value=self.access_logs_bucket.bucket_name,
            description="S3 bucket for access logs audit trail",
        )

        cdk.CfnOutput(
            self,
            "GlueDatabaseName",
            value=f"{env_prefix}_analytics_db",
            description=f"Glue database for analytics data ({environment})",
        )

        # Store for cross-stack references
        self.glue_database_name = f"{env_prefix}_analytics_db"
