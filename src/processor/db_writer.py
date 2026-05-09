"""
Writes decoded blockchain events to Aurora PostgreSQL.
Upserts policy, claim, and payment records; inserts raw blockchain_events rows.
"""
import json
import logging
import os
import boto3
from datetime import datetime, timezone
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from functools import lru_cache

logger = logging.getLogger(__name__)

_secrets = boto3.client("secretsmanager", region_name=os.environ.get("AWS_REGION", "us-east-1"))


@lru_cache(maxsize=1)
def _get_engine():
    secret_arn = os.environ["DB_SECRET_ARN"]
    creds = json.loads(_secrets.get_secret_value(SecretId=secret_arn)["SecretString"])
    url = (
        f"postgresql+psycopg2://{creds['username']}:{creds['password']}"
        f"@{creds['host']}:{creds.get('port', 5432)}/{creds['dbname']}"
    )
    return create_engine(url, pool_size=2, max_overflow=0, pool_pre_ping=True)


Session = sessionmaker()


def write_event(decoded: dict) -> None:
    Session.configure(bind=_get_engine())
    session = Session()
    try:
        _insert_blockchain_event(session, decoded)
        handler = _EVENT_HANDLERS.get(decoded["eventName"])
        if handler:
            handler(session, decoded)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _insert_blockchain_event(session, decoded: dict) -> None:
    session.execute(text("""
        INSERT INTO blockchain_events (tx_hash, block_number, event_name, event_data, chain_policy_id)
        VALUES (:tx_hash, :block_number, :event_name, :event_data, :chain_policy_id)
        ON CONFLICT (tx_hash) DO NOTHING
    """), {
        "tx_hash":         decoded["transactionHash"],
        "block_number":    decoded["blockNumber"],
        "event_name":      decoded["eventName"],
        "event_data":      json.dumps(decoded["args"], default=str),
        "chain_policy_id": decoded["args"].get("policyId"),
    })


def _on_policy_created(session, decoded: dict) -> None:
    args = decoded["args"]
    session.execute(text("""
        UPDATE policies
        SET chain_policy_id = :tx_hash, status = 'active', updated_at = now()
        WHERE id = (
            SELECT id FROM policies
            WHERE holder_address = :holder AND status = 'pending_chain'
            ORDER BY created_at DESC LIMIT 1
        )
    """), {
        "tx_hash": decoded["transactionHash"],
        "holder":  args.get("holder", ""),
    })


def _on_premium_received(session, decoded: dict) -> None:
    args = decoded["args"]
    session.execute(text("""
        UPDATE payments
        SET tx_hash = :tx_hash, status = 'confirmed', updated_at = now()
        WHERE policy_id = (
            SELECT id FROM policies WHERE chain_policy_id = :chain_policy_id LIMIT 1
        ) AND status = 'pending'
    """), {
        "tx_hash":         decoded["transactionHash"],
        "chain_policy_id": args.get("policyId"),
    })


def _on_claim_triggered(session, decoded: dict) -> None:
    args = decoded["args"]
    session.execute(text("""
        INSERT INTO claims (policy_id, chain_claim_id, trigger_value, trigger_params, status, triggered_at)
        SELECT p.id, :chain_claim_id, :trigger_value, :trigger_params, 'triggered', now()
        FROM policies p WHERE p.chain_policy_id = :chain_policy_id
        ON CONFLICT DO NOTHING
    """), {
        "chain_claim_id":  decoded["transactionHash"],
        "chain_policy_id": args.get("policyId"),
        "trigger_value":   str(args.get("observedValue", 0)),
        "trigger_params":  json.dumps({"threshold": str(args.get("threshold", 0))}),
    })


def _on_payout_sent(session, decoded: dict) -> None:
    args = decoded["args"]
    session.execute(text("""
        UPDATE claims
        SET payout_tx_hash = :tx_hash, payout_amount = :amount, status = 'paid'
        WHERE chain_claim_id = (
            SELECT chain_claim_id FROM claims
            JOIN policies ON claims.policy_id = policies.id
            WHERE policies.chain_policy_id = :chain_policy_id
            LIMIT 1
        )
    """), {
        "tx_hash":         decoded["transactionHash"],
        "amount":          str(args.get("amount", 0)),
        "chain_policy_id": args.get("policyId"),
    })


_EVENT_HANDLERS = {
    "PolicyCreated":    _on_policy_created,
    "PremiumReceived":  _on_premium_received,
    "ClaimTriggered":   _on_claim_triggered,
    "PayoutSent":       _on_payout_sent,
}
