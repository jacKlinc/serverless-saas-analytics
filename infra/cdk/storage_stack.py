import aws_cdk as cdk
from aws_cdk import Stack, aws_s3 as s3, aws_iam as iam, aws_glue as glue
from constructs import Construct


class StorageStack(Stack):
    # pylint: disable=too-few-public-methods
    """Stack for storage infrastructure: S3 buckets, Glue Database and Crawler."""

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Create access logging bucket
        self.access_logs_bucket = s3.Bucket(
            self,
            "AnalyticsAccessLogsBucket",
            bucket_name=f"{self.stack_name.lower()}-access-logs",
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        )

        # Create an S3 bucket to store ingested analytics data
        self.data_lake_bucket = s3.Bucket(
            self,
            "AnalyticsDataLake",
            bucket_name=f"{self.stack_name.lower()}-analytics-data-lake",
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
        analytics_database = glue.CfnDatabase(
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
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AWSGlueServiceRole"
                )
            ],
        )

        # Grant Glue crawler read access to S3 processed/ prefix
        self.data_lake_bucket.grant_read(glue_crawler_role, "processed/*")

        # Add comprehensive Glue permissions for catalog operations
        glue_crawler_role.add_to_policy(
            iam.PolicyStatement(
                actions=[
                    "glue:GetDatabase",
                    "glue:GetTable",
                    "glue:GetTables",
                    "glue:CreateTable",
                    "glue:UpdateTable",
                    "glue:DeleteTable",
                    "glue:GetPartition",
                    "glue:GetPartitions",
                    "glue:CreatePartition",
                    "glue:UpdatePartition",
                    "glue:BatchCreatePartition",
                    "glue:BatchGetPartition",
                    "glue:BatchDeletePartition",
                ],
                resources=[
                    f"arn:aws:glue:{self.region}:{self.account}:catalog",
                    f"arn:aws:glue:{self.region}:{self.account}:database/analytics_db",
                    f"arn:aws:glue:{self.region}:{self.account}:table/analytics_db/*",
                ],
            )
        )

        # Define table schema (TODO: auto-generate from UserEvent schema)
        events_table_schema = {
            # Core event fields
            "user_id": "string",
            "event_type": "string",
            "timestamp": "string",
            "session_id": "string",
            "client_type": "string",
            "processed_at": "string",
            "processing_version": "string",
            # Flattened properties (common)
            "prop_user_agent": "string",
            "prop_ip_address": "string",
            # Page view properties
            "prop_page": "string",
            "prop_referrer": "string",
            "prop_duration_seconds": "int",
            # Product properties
            "prop_product_id": "string",
            "prop_product_name": "string",
            "prop_price": "double",
            "prop_quantity": "int",
            # Purchase properties
            "prop_revenue": "double",
            "prop_items": "int",
            "prop_payment_method": "string",
            # Feature properties
            "prop_feature_name": "string",
            # Signup properties
            "prop_plan_type": "string",
            "prop_referral_source": "string",
        }

        # Manually create Glue table with partition projection
        events_table = glue.CfnTable(
            self,
            "AnalyticsEventsTable",
            catalog_id=self.account,
            database_name="analytics_db",
            table_input=glue.CfnTable.TableInputProperty(
                name="events",
                description="Analytics events with automatic partition discovery",
                table_type="EXTERNAL_TABLE",
                parameters={
                    "classification": "json",
                    "typeOfData": "file",
                    # Enable partition projection for automatic partition discovery
                    "projection.enabled": "true",
                    "projection.year.type": "integer",
                    "projection.year.range": "2024,2030",
                    "projection.month.type": "integer",
                    "projection.month.range": "1,12",
                    "projection.month.digits": "2",
                    "projection.day.type": "integer",
                    "projection.day.range": "1,31",
                    "projection.day.digits": "2",
                    "projection.hour.type": "integer",
                    "projection.hour.range": "0,23",
                    "projection.hour.digits": "2",
                    "storage.location.template": f"s3://{self.data_lake_bucket.bucket_name}/processed/${{year}}/${{month}}/${{day}}/${{hour}}",
                },
                partition_keys=[
                    glue.CfnTable.ColumnProperty(name=key, type="int")
                    for key in ["year", "month", "day", "hour"]
                ],
                storage_descriptor=glue.CfnTable.StorageDescriptorProperty(
                    columns=[
                        glue.CfnTable.ColumnProperty(name=name, type=col_type)
                        for name, col_type in events_table_schema.items()
                    ],
                    location=f"s3://{self.data_lake_bucket.bucket_name}/processed/",
                    input_format="org.apache.hadoop.mapred.TextInputFormat",
                    output_format="org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat",
                    compressed=False,
                    serde_info=glue.CfnTable.SerdeInfoProperty(
                        serialization_library="org.openx.data.jsonserde.JsonSerDe",
                        parameters={
                            "serialization.format": "1",
                            "ignore.malformed.json": "true",
                        },
                    ),
                ),
            ),
        )

        # Explicit dependency: table must be created after database
        events_table.add_dependency(analytics_database)

        # Create crawler to update schema (targets existing table only)
        crawler = glue.CfnCrawler(
            self,
            "AnalyticsEventsCrawler",
            name="analytics-events-crawler",
            role=glue_crawler_role.role_arn,
            database_name="analytics_db",
            schedule=glue.CfnCrawler.ScheduleProperty(
                schedule_expression="cron(0 0 ? * MON *)"  # Every Monday at midnight UTC
            ),
            targets=glue.CfnCrawler.TargetsProperty(
                catalog_targets=[
                    glue.CfnCrawler.CatalogTargetProperty(
                        database_name="analytics_db",
                        tables=["events"],  # Only update existing events table
                    )
                ]
            ),
            description="Updates schema for events table (does not create new tables)",
            schema_change_policy=glue.CfnCrawler.SchemaChangePolicyProperty(
                update_behavior="UPDATE_IN_DATABASE", delete_behavior="LOG"
            ),
        )

        # Crawler depends on table existing
        crawler.add_dependency(events_table)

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
            value="analytics_db",
            description="Glue database for analytics data",
        )

        cdk.CfnOutput(
            self,
            "GlueTableName",
            value="events",
            description="Glue table for analytics events with partition projection",
        )

        # Store for cross-stack references
        self.glue_database_name = "analytics_db"
