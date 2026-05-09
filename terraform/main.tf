terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.50"
    }
  }
}

provider "aws" {
  region = var.aws_region
  default_tags {
    tags = {
      Project     = "parametric-insurance"
      Component   = "indexer"
      Environment = var.environment
      ManagedBy   = "terraform"
    }
  }
}

# ── Reference shared infrastructure from the API repo ─────────────────────────
data "terraform_remote_state" "api" {
  backend = "s3"
  config = {
    bucket = "parametric-insurance-tfstate"
    key    = "api/${var.environment}/terraform.tfstate"
    region = var.aws_region
  }
}

# ── SQS (indexer-sync queue lives in the API repo; we just reference it) ──────
# The indexer-sync queue ARN is an output from the api remote state.
locals {
  vpc_id             = data.terraform_remote_state.api.outputs.vpc_id
  private_subnet_ids = data.terraform_remote_state.api.outputs.private_subnet_ids
  lambda_sg_id       = data.terraform_remote_state.api.outputs.lambda_security_group_id
  db_secret_arn      = data.terraform_remote_state.api.outputs.db_secret_arn
}

# ── Lambda: Event Listener ─────────────────────────────────────────────────────
module "lambda_listener" {
  source        = "./modules/lambda"
  function_name = "parametric-insurance-indexer-listener-${var.environment}"
  handler       = "src/listener/handler.lambda_handler"
  source_dir    = "${path.root}/../"
  timeout       = 120
  environment_vars = {
    INDEXER_SYNC_QUEUE_URL        = var.indexer_sync_queue_url
    BLOCKCHAIN_SECRET_ARN         = var.blockchain_secret_arn
    CONTRACT_ADDRESSES_SECRET_ARN = var.contract_addresses_secret_arn
    CHECKPOINT_PARAM_NAME         = "/parametric-insurance/indexer/last-block/${var.environment}"
    BLOCK_BATCH_SIZE              = "100"
    ENVIRONMENT                   = var.environment
    AWS_REGION                    = var.aws_region
  }
  vpc_id             = local.vpc_id
  subnet_ids         = local.private_subnet_ids
  security_group_ids = [local.lambda_sg_id]
  secret_arns        = [var.blockchain_secret_arn, var.contract_addresses_secret_arn]
  ssm_param_arns     = ["/parametric-insurance/indexer/last-block/${var.environment}"]
}

# ── Lambda: Indexer Processor ─────────────────────────────────────────────────
module "lambda_processor" {
  source        = "./modules/lambda"
  function_name = "parametric-insurance-indexer-processor-${var.environment}"
  handler       = "src/processor/handler.lambda_handler"
  source_dir    = "${path.root}/../"
  timeout       = 60
  environment_vars = {
    DB_SECRET_ARN = local.db_secret_arn
    ENVIRONMENT   = var.environment
    AWS_REGION    = var.aws_region
  }
  vpc_id             = local.vpc_id
  subnet_ids         = local.private_subnet_ids
  security_group_ids = [local.lambda_sg_id]
  sqs_trigger_arn    = var.indexer_sync_queue_arn
  secret_arns        = [local.db_secret_arn]
}

# ── EventBridge Scheduler → Listener ──────────────────────────────────────────
module "eventbridge_listener" {
  source        = "./modules/eventbridge"
  name          = "parametric-insurance-indexer-poll-${var.environment}"
  schedule      = var.listener_schedule
  lambda_arn    = module.lambda_listener.function_arn
  lambda_name   = module.lambda_listener.function_name
}
