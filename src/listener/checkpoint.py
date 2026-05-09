"""
Checkpoint store using SSM Parameter Store.
Tracks the last fully-indexed block number to avoid re-processing.
"""
import os
import boto3
import logging

logger = logging.getLogger(__name__)

_ssm = boto3.client("ssm", region_name=os.environ.get("AWS_REGION", "us-east-1"))
PARAM_NAME = os.environ.get(
    "CHECKPOINT_PARAM_NAME",
    f"/parametric-insurance/indexer/last-block/{os.environ.get('ENVIRONMENT', 'dev')}"
)


def get_last_block() -> int | None:
    try:
        response = _ssm.get_parameter(Name=PARAM_NAME)
        return int(response["Parameter"]["Value"])
    except _ssm.exceptions.ParameterNotFound:
        return None
    except Exception:
        logger.exception("Failed to read checkpoint from SSM")
        return None


def save_last_block(block_number: int) -> None:
    try:
        _ssm.put_parameter(
            Name=PARAM_NAME,
            Value=str(block_number),
            Type="String",
            Overwrite=True,
        )
    except Exception:
        logger.exception("Failed to save checkpoint to SSM (block=%d)", block_number)
