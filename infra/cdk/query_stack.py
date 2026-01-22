from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Stack,
    aws_s3 as s3,
    aws_lambda as _lambda,
    aws_apigateway as apigateway,
    aws_iam as iam,
    aws_athena as athena,
)
from constructs import Construct

FUNCTIONS_DIR = Path(__file__).parents[1] / "functions"


class QueryStack(Stack):
    """Stack for Athena queries and analytics API."""

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        data_lake_bucket_name: str,
        environment: str,
        **kwargs,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.environment = environment
        env_prefix = environment.lower()

        # Reference existing data lake bucket
        data_lake_bucket = s3.Bucket.from_bucket_name(
            self, "DataLakeBucket", bucket_name=data_lake_bucket_name
        )

        # S3 bucket for Athena query results
        query_results_bucket = s3.Bucket(
            self,
            "QueryResultsBucket",
            bucket_name=f"{env_prefix}-{self.stack_name.lower()}-athena-results",
            removal_policy=cdk.RemovalPolicy.DESTROY,
            auto_delete_objects=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
        )

        # Lifecycle: Delete query results after 7 days
        query_results_bucket.add_lifecycle_rule(expiration=cdk.Duration.days(7))

        # Query API Lambda function
        query_api_dir = str(FUNCTIONS_DIR / "query_api")
        query_api_function = _lambda.Function(
            self,
            "QueryApi",
            runtime=_lambda.Runtime.PYTHON_3_13,
            handler="app.lambda_handler",
            code=_lambda.Code.from_asset(query_api_dir),
            function_name=f"{self.stack_name}-query-api",
            timeout=cdk.Duration.minutes(1),
            memory_size=512,
            environment={
                "ATHENA_DATABASE": f"{env_prefix}_analytics_db",
                "ATHENA_RESULTS_BUCKET": query_results_bucket.bucket_name,
                "DATA_LAKE_BUCKET": data_lake_bucket_name,
            },
        )

        # Grant permissions
        data_lake_bucket.grant_read(query_api_function, "processed/*")
        query_results_bucket.grant_read_write(query_api_function)

        # Athena query permissions
        query_api_function.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "athena:StartQueryExecution",
                    "athena:GetQueryExecution",
                    "athena:GetQueryResults",
                    "glue:GetDatabase",
                    "glue:GetTable",
                    "glue:GetPartitions",
                ],
                resources=["*"],  # TODO: fix me
            )
        )

        # API Gateway for Query API
        query_api = apigateway.RestApi(
            self,
            "QueryRestApi",
            rest_api_name=f"{self.stack_name}-query-api",
            description="API for running analytics queries",
        )

        query_resource = query_api.root.add_resource("query")
        query_resource.add_method(
            "POST", apigateway.LambdaIntegration(query_api_function)
        )

        cdk.CfnOutput(
            self,
            "QueryApiEndpoint",
            value=query_api.url,
            description="Query API endpoint",
        )

        cdk.CfnOutput(
            self,
            "AthenaResultsBucket",
            value=query_results_bucket.bucket_name,
            description="S3 bucket for Athena query results",
        )

        # Create Athena Workgroup for Metabase queries
        athena_workgroup = athena.CfnWorkGroup(
            self,
            "MetabaseWorkgroup",
            name=f"{self.stack_name}-metabase-workgroup",
            work_group_configuration=athena.CfnWorkGroup.WorkGroupConfigurationProperty(
                result_configuration=athena.CfnWorkGroup.ResultConfigurationProperty(
                    output_location=f"s3://{query_results_bucket.bucket_name}/metabase/",
                    encryption_configuration=athena.CfnWorkGroup.EncryptionConfigurationProperty(
                        encryption_option="SSE_S3"
                    ),
                ),
                enforce_work_group_configuration=True,
                publish_cloud_watch_metrics_enabled=True,
            ),
            description="Athena workgroup for Metabase analytics",
        )

        cdk.CfnOutput(
            self,
            "AthenaWorkgroup",
            value=athena_workgroup.name,
            description="Athena workgroup for Metabase",
        )

        cdk.CfnOutput(
            self,
            "AthenaDatabase",
            value=f"{env_prefix}_analytics_db",
            description=f"Glue database name ({environment})",
        )

        # Store for frontend access
        self.query_api_endpoint = query_api.url
        self.query_api_function = query_api_function
