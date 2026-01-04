from os import getenv

import aws_cdk as cdk
from dotenv import load_dotenv

from cdk.cdk_stack import CdkStack

load_dotenv()


app = cdk.App()
CdkStack(
    app,
    "CdkStack",
    env=cdk.Environment(account=getenv("AWS_ACCOUNT_ID"), region=getenv("AWS_REGION")),
)

app.synth()
