environment          = "dev"
aws_region           = "us-east-1"
listener_schedule    = "rate(1 minute)"
# Supply these from API repo outputs or CI/CD pipeline:
# indexer_sync_queue_url        = "..."
# indexer_sync_queue_arn        = "..."
# blockchain_secret_arn         = "..."
# contract_addresses_secret_arn = "..."
