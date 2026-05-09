"""
Event Listener Lambda.
Triggered by EventBridge Scheduler (every 30 seconds).
Polls the Ethereum node for new logs from the smart contracts,
then enqueues raw events to SQS for the Indexer Processor.
"""
import json
import logging
import os
import boto3
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware
from .blockchain_client import get_web3, get_contract_addresses
from .checkpoint import get_last_block, save_last_block

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

_sqs = boto3.client("sqs", region_name=os.environ.get("AWS_REGION", "us-east-1"))
INDEXER_SYNC_QUEUE_URL = os.environ["INDEXER_SYNC_QUEUE_URL"]
BLOCK_BATCH_SIZE       = int(os.environ.get("BLOCK_BATCH_SIZE", "100"))


def lambda_handler(event: dict, context) -> dict:
    w3         = get_web3()
    addresses  = get_contract_addresses()
    latest     = w3.eth.block_number
    from_block = get_last_block()

    if from_block is None:
        from_block = max(0, latest - 1000)  # bootstrap: look back ~1000 blocks

    to_block = min(latest, from_block + BLOCK_BATCH_SIZE)

    if from_block >= to_block:
        logger.info("No new blocks to index (latest=%d)", latest)
        return {"indexed": 0, "fromBlock": from_block, "toBlock": to_block}

    logger.info("Fetching logs from block %d to %d", from_block, to_block)

    contract_list = [
        addresses["policyRegistry"],
        addresses["premiumVault"],
        addresses["claimsProcessor"],
    ]

    logs = w3.eth.get_logs({
        "fromBlock": from_block,
        "toBlock":   to_block,
        "address":   [Web3.to_checksum_address(a) for a in contract_list],
    })

    logger.info("Found %d log entries", len(logs))

    enqueued = 0
    for log in logs:
        try:
            _sqs.send_message(
                QueueUrl=INDEXER_SYNC_QUEUE_URL,
                MessageBody=json.dumps({
                    "blockNumber":       log["blockNumber"],
                    "transactionHash":   log["transactionHash"].hex(),
                    "logIndex":          log["logIndex"],
                    "address":           log["address"],
                    "topics":            [t.hex() for t in log["topics"]],
                    "data":              log["data"].hex() if isinstance(log["data"], bytes) else log["data"],
                    "removed":           log.get("removed", False),
                }),
            )
            enqueued += 1
        except Exception:
            logger.exception("Failed to enqueue log from tx %s", log["transactionHash"].hex())

    save_last_block(to_block + 1)
    logger.info("Enqueued %d events. Next start block: %d", enqueued, to_block + 1)
    return {"indexed": enqueued, "fromBlock": from_block, "toBlock": to_block}
