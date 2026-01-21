from os import getenv

import aws_cdk as cdk
from dotenv import load_dotenv

from cdk.api_stack import ApiStack
from cdk.query_stack import QueryStack

load_dotenv()

AWS_ACCOUNT_ID = getenv("AWS_ACCOUNT_ID")
AWS_REGION = getenv("AWS_REGION")

app = cdk.App()

# Create API Stack with data ingestion and processing
api_stack = ApiStack(
    app,
    "ApiStack",
    env=cdk.Environment(account=getenv("AWS_ACCOUNT_ID"), region=getenv("AWS_REGION")),
)

# Create Query Stack for Athena queries
query_stack = QueryStack(
    app,
    "QueryStack",
    data_lake_bucket_name=api_stack.data_lake_bucket_name,
    env=cdk.Environment(account=AWS_ACCOUNT_ID, region=AWS_REGION),
)

# QueryStack depends on ApiStack resources
query_stack.add_dependency(api_stack)

app.synth()
