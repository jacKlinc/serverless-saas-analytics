from os import getenv

import aws_cdk as cdk
from dotenv import load_dotenv

from cdk.storage_stack import StorageStack
from cdk.ingestion_stack import IngestionStack
from cdk.processing_stack import ProcessingStack
from cdk.query_stack import QueryStack
from cdk.doc_stack import DocStack

load_dotenv()

cdk_env = cdk.Environment(account=getenv("AWS_ACCOUNT_ID"), region=getenv("AWS_REGION"))

app = cdk.App()

# Create Storage Stack (S3, Glue Database, Crawler)
storage_stack = StorageStack(app, "StorageStack", env=cdk_env)

# Create Ingestion Stack (API Gateway, Lambda, Firehose)
ingestion_stack = IngestionStack(
    app, "IngestionStack", data_lake_bucket=storage_stack.data_lake_bucket, env=cdk_env
)
ingestion_stack.add_dependency(storage_stack)

# Create Processing Stack (Data processor Lambda)
processing_stack = ProcessingStack(
    app,
    "ProcessingStack",
    data_lake_bucket_name=storage_stack.data_lake_bucket.bucket_name,
    env=cdk_env,
)
processing_stack.add_dependency(storage_stack)

# Create Query Stack (Athena, Query API)
query_stack = QueryStack(
    app,
    "QueryStack",
    data_lake_bucket_name=storage_stack.data_lake_bucket.bucket_name,
    env=cdk_env,
)
query_stack.add_dependency(storage_stack)

doc_stack = DocStack(app, "DocStack")

app.synth()
