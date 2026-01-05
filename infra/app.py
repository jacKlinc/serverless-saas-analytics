from os import getenv

import aws_cdk as cdk
from dotenv import load_dotenv

from cdk.api_stack import ApiStack

load_dotenv()


app = cdk.App()
ApiStack(
    app,
    "ApiStack",
    env=cdk.Environment(account=getenv("AWS_ACCOUNT_ID"), region=getenv("AWS_REGION")),
)

app.synth()
