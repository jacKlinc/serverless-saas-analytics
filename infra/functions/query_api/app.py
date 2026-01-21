import asyncio
import json
import logging
import os
from typing import Dict, Any

import boto3


logger = logging.getLogger()
logger.setLevel(logging.INFO)

ATHENA_DATABASE = os.environ.get("ATHENA_DATABASE")
ATHENA_RESULTS_BUCKET = os.environ.get("ATHENA_RESULTS_BUCKET")
DATA_LAKE_BUCKET = os.environ.get("DATA_LAKE_BUCKET")


def parse_athena_results(results: Dict):
    """Parse Athena query results into a structured format."""
    rows = results["ResultSet"]["Rows"]
    if len(rows) == 0:
        return {"columns": [], "data": []}

    # Extract column names from first row
    columns = [col["VarCharValue"] for col in rows[0]["Data"]]

    # Extract data rows
    data = []
    for row in rows[1:]:  # Skip header row
        row_data = {
            columns[i]: col.get("VarCharValue", None)
            for i, col in enumerate(row["Data"])
        }
        data.append(row_data)

    return {"columns": columns, "data": data}


async def execute_query(query: str) -> Dict[str, Any]:
    """Execute an Athena query and return results."""
    logger.info("Executing query: %s", query)

    # Initialize Athena client
    athena = boto3.client("athena")

    # Start query execution
    response = athena.start_query_execution(
        QueryString=query,
        QueryExecutionContext={"Database": ATHENA_DATABASE},
        ResultConfiguration={"OutputLocation": f"s3://{ATHENA_RESULTS_BUCKET}/"},
    )

    query_execution_id = response["QueryExecutionId"]
    logger.info("Query execution ID: %s", query_execution_id)

    # Wait for query to complete
    max_attempts = 60
    for _ in range(max_attempts):
        execution = athena.get_query_execution(QueryExecutionId=query_execution_id)
        state = execution["QueryExecution"]["Status"]["State"]

        if state == "SUCCEEDED":
            logger.info("Query succeeded")
            break
        if state in ["FAILED", "CANCELLED"]:
            error_message = execution["QueryExecution"]["Status"].get(
                "StateChangeReason", "Unknown error"
            )
            logger.error("Query failed: %s", error_message)
            raise RuntimeError(f"Query failed: {error_message}")

        await asyncio.sleep(1)

    # Get query results
    results = athena.get_query_results(QueryExecutionId=query_execution_id)

    return parse_athena_results(results)


async def main(event: dict, _):
    """Lambda function to execute Athena queries."""
    logger.info("Received event: %s", json.dumps(event))

    # Extract body if coming from API Gateway
    if "body" in event and isinstance(event["body"], str):
        body = json.loads(event["body"])
    else:
        body = event

    query = body.get("query")
    if not query:
        return {
            "statusCode": 400,
            "body": json.dumps({"error": "Missing 'query' parameter"}),
        }

    # Execute query
    results = await execute_query(query)

    return {
        "statusCode": 200,
        "body": json.dumps(
            {
                "message": "Query executed successfully",
                "results": results,
                "row_count": len(results["data"]),
            }
        ),
    }


def lambda_handler(event, context):
    return asyncio.run(main(event, context))
