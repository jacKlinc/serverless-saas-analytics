from pathlib import Path

import aws_cdk as cdk
from aws_cdk import (
    Stack,
    Duration,
    aws_lambda as _lambda,
    aws_lambda_event_sources as lambda_events,
    aws_s3 as s3,
    aws_s3_notifications as s3n,
    aws_iam as iam,
    aws_sqs as sqs,
    aws_sns as sns,
    aws_sns_subscriptions as sns_subs,
)
from constructs import Construct


class DocStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # TODO: add stack name to resource names
        s3_bucket = s3.Bucket(
            self,
            "DocumentBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            versioned=True,
        )

        # Create DLQ and topic
        dlq = sqs.Queue(self, "DeadLetterQueue", retention_period=Duration.days(1))
        dead_letter_queue = sqs.DeadLetterQueue(max_receive_count=1, queue=dlq)
        # max_receive_count?

        upload_queue = sqs.Queue(
            self,
            "DocumentQueue",
            dead_letter_queue=dead_letter_queue,
            visibility_timeout=Duration.seconds(30),
        )
        # visibility_timeout?
        sqs_subscription = sns_subs.SqsSubscription(
            upload_queue, raw_message_delivery=True
        )
        # raw_message_delivery?
        upload_topic = sns.Topic(self, id="UploadTopic")
        upload_topic.add_subscription(sqs_subscription)

        #
        s3_bucket.add_event_notification(
            s3.EventType.OBJECT_CREATED_PUT,
            s3n.SnsDestination(upload_topic),
            s3.NotificationKeyFilter(prefix="uploads", suffix=".csv"),
        )

        document_parser_lambda = _lambda.Function(
            self,
            "DocumentProcessorLambda",
            runtime=_lambda.Runtime.PYTHON_3_13,
            handler="app.lambda_handler",
            code=_lambda.Code.from_asset(
                path=str(Path(__file__).parents[1] / "functions" / "docs_parser")
            ),
            function_name=f"{self.stack_name}-doc-processor",
            timeout=Duration.seconds(5),
        )
        # Bind Lambda to SQS Queue
        event_source = lambda_events.SqsEventSource(upload_queue)
        document_parser_lambda.add_event_source(event_source)

        s3_bucket.grant_read(document_parser_lambda)
