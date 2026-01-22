from os import getenv

import aws_cdk as cdk
from dotenv import load_dotenv

from cdk.storage_stack import StorageStack
from cdk.ingestion_stack import IngestionStack
from cdk.processing_stack import ProcessingStack
from cdk.query_stack import QueryStack

load_dotenv()

# Get environment from env var (defaults to 'prod')
ENVIRONMENT = getenv("ENVIRONMENT")  # 'prod' or 'staging'
if not ENVIRONMENT:
    raise ValueError("ENVIRONMENT variable not set in environment")

cdk_env = cdk.Environment(account=getenv("AWS_ACCOUNT_ID"), region=getenv("AWS_REGION"))

app = cdk.App()

# Stack name prefix based on environment
stack_prefix = ENVIRONMENT.capitalize()

# Create Storage Stack (S3, Glue Database, Crawler)
storage_stack = StorageStack(
    app, f"{stack_prefix}StorageStack", env=cdk_env, environment=ENVIRONMENT
)

# Create Ingestion Stack (API Gateway, Lambda, Firehose)
ingestion_stack = IngestionStack(
    app,
    f"{stack_prefix}IngestionStack",
    data_lake_bucket=storage_stack.data_lake_bucket,
    env=cdk_env,
    environment=ENVIRONMENT,
)
ingestion_stack.add_dependency(storage_stack)

# Create Processing Stack (Data processor Lambda)
processing_stack = ProcessingStack(
    app,
    f"{stack_prefix}ProcessingStack",
    data_lake_bucket_name=storage_stack.data_lake_bucket.bucket_name,
    env=cdk_env,
    environment=ENVIRONMENT,
)
processing_stack.add_dependency(storage_stack)

# Create Query Stack (Athena, Query API)
query_stack = QueryStack(
    app,
    f"{stack_prefix}QueryStack",
    data_lake_bucket_name=storage_stack.data_lake_bucket.bucket_name,
    env=cdk_env,
    environment=ENVIRONMENT,
)
query_stack.add_dependency(storage_stack)

app.synth()
