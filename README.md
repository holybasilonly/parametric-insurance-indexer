# parametric-insurance-indexer

Blockchain → PostgreSQL sync service (Web2 bridge).
Two Python Lambda functions keep Aurora PostgreSQL in sync with on-chain events.

## How it works

1. **Event Listener Lambda** runs on EventBridge schedule (every 30s in prod).
   - Queries `eth_getLogs` for all three contracts from the last checkpoint block.
   - Enqueues raw log JSON to the `indexer-sync-queue` SQS queue.
   - Saves checkpoint (last processed block) to SSM Parameter Store.

2. **Indexer Processor Lambda** is triggered by SQS.
   - Decodes ABI-encoded event data using contract ABIs in `src/listener/abi/`.
   - Upserts decoded data into Aurora PostgreSQL (policies, claims, payments, blockchain_events).

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

## Terraform

Depends on the `parametric-insurance-api` remote state for VPC, subnets, and DB credentials.

```bash
cd terraform
terraform init
terraform plan  -var-file environments/dev.tfvars \
  -var="indexer_sync_queue_url=<from api outputs>" \
  -var="indexer_sync_queue_arn=<from api outputs>"  \
  -var="blockchain_secret_arn=<from api outputs>"   \
  -var="contract_addresses_secret_arn=<from contracts outputs>"
terraform apply -var-file environments/dev.tfvars ...
```
