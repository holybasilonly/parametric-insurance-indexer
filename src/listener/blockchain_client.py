"""
Web3 client and contract address factory for the indexer listener.
"""
import json
import os
import boto3
from functools import lru_cache
from web3 import Web3
from web3.middleware import ExtraDataToPOAMiddleware

_secrets = boto3.client("secretsmanager", region_name=os.environ.get("AWS_REGION", "us-east-1"))


@lru_cache(maxsize=1)
def get_web3() -> Web3:
    secret_arn = os.environ["BLOCKCHAIN_SECRET_ARN"]
    secret     = json.loads(_secrets.get_secret_value(SecretId=secret_arn)["SecretString"])
    w3 = Web3(Web3.HTTPProvider(secret["rpc_url"], request_kwargs={"timeout": 30}))
    w3.middleware_onion.inject(ExtraDataToPOAMiddleware, layer=0)
    if not w3.is_connected():
        raise RuntimeError("Cannot connect to Ethereum node")
    return w3


@lru_cache(maxsize=1)
def get_contract_addresses() -> dict:
    secret_arn = os.environ["CONTRACT_ADDRESSES_SECRET_ARN"]
    return json.loads(_secrets.get_secret_value(SecretId=secret_arn)["SecretString"])
