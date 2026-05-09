"""
ABI event decoders.
Matches log topics to known event signatures and decodes the event data.
"""
import json
import logging
from pathlib import Path
from web3 import Web3
from eth_abi import decode as abi_decode

logger = logging.getLogger(__name__)

_ABI_DIR = Path(__file__).parent.parent / "listener" / "abi"


def _load_abi(name: str) -> list:
    with open(_ABI_DIR / f"{name}.json") as f:
        return json.load(f)["abi"]


def _build_event_map() -> dict:
    """
    Returns a dict mapping event topic0 (hex) → { name, abi_entry, contract }
    for all known contracts.
    """
    contracts = {
        "PolicyRegistry":  _load_abi("PolicyRegistry"),
        "PremiumVault":    _load_abi("PremiumVault"),
        "ClaimsProcessor": _load_abi("ClaimsProcessor"),
    }
    event_map = {}
    for contract_name, abi in contracts.items():
        for item in abi:
            if item.get("type") != "event":
                continue
            input_types = ",".join(i["type"] for i in item.get("inputs", []))
            signature   = f"{item['name']}({input_types})"
            topic0      = Web3.keccak(text=signature).hex()
            event_map[topic0] = {
                "name":     item["name"],
                "inputs":   item["inputs"],
                "contract": contract_name,
            }
    return event_map


_EVENT_MAP = _build_event_map()


def decode_log(raw: dict) -> dict | None:
    """
    Decode a raw Ethereum log dict into a structured event dict.
    Returns None if the event is not recognised.
    """
    topics = raw.get("topics", [])
    if not topics:
        return None

    topic0  = topics[0]
    event   = _EVENT_MAP.get(topic0)
    if not event:
        return None

    indexed_inputs     = [i for i in event["inputs"] if i.get("indexed")]
    non_indexed_inputs = [i for i in event["inputs"] if not i.get("indexed")]

    decoded_indexed = {}
    for i, inp in enumerate(indexed_inputs):
        if i + 1 < len(topics):
            raw_topic = bytes.fromhex(topics[i + 1].lstrip("0x"))
            decoded_indexed[inp["name"]] = _decode_value(inp["type"], raw_topic)

    decoded_data = {}
    if non_indexed_inputs and raw.get("data") and raw["data"] not in ("0x", ""):
        types  = [i["type"] for i in non_indexed_inputs]
        data   = bytes.fromhex(raw["data"].lstrip("0x"))
        values = abi_decode(types, data)
        for inp, val in zip(non_indexed_inputs, values):
            decoded_data[inp["name"]] = val

    return {
        "eventName":       event["name"],
        "contractName":    event["contract"],
        "contractAddress": raw["address"],
        "transactionHash": raw["transactionHash"],
        "blockNumber":     raw["blockNumber"],
        "logIndex":        raw.get("logIndex", 0),
        "args":            {**decoded_indexed, **decoded_data},
    }


def _decode_value(type_str: str, raw: bytes):
    if type_str == "address":
        return Web3.to_checksum_address("0x" + raw[-20:].hex())
    if type_str == "bytes32":
        return "0x" + raw.hex()
    try:
        (value,) = abi_decode([type_str], raw.rjust(32, b"\x00"))
        return value
    except Exception:
        return raw.hex()
