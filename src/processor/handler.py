"""
Indexer Processor Lambda.
Triggered by SQS (indexer-sync-queue).
Decodes ABI-encoded on-chain events and upserts them into Aurora PostgreSQL.
"""
import json
import logging
import os
import boto3
from .decoders import decode_log
from .db_writer import write_event

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def lambda_handler(event: dict, context) -> dict:
    processed = 0
    for record in event.get("Records", []):
        try:
            raw = json.loads(record["body"])
            decoded = decode_log(raw)
            if decoded:
                write_event(decoded)
                processed += 1
                logger.info(
                    "Indexed event: %s tx=%s block=%d",
                    decoded["eventName"],
                    raw["transactionHash"],
                    raw["blockNumber"],
                )
            else:
                logger.debug("Skipped unrecognised log from %s", raw.get("address"))
        except Exception:
            logger.exception("Failed to process record messageId=%s", record.get("messageId"))
            raise  # Let SQS retry → DLQ after maxReceiveCount

    return {"processed": processed}
