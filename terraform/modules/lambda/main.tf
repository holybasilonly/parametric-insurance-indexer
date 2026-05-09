data "archive_file" "zip" {
  type        = "zip"
  source_dir  = var.source_dir
  output_path = "${path.module}/dist/${var.function_name}.zip"
  excludes    = [".git", "__pycache__", "*.pyc", "terraform", ".env*", "tests"]
}

resource "aws_iam_role" "lambda" {
  name = "${var.function_name}-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{ Action = "sts:AssumeRole"; Effect = "Allow"; Principal = { Service = "lambda.amazonaws.com" } }]
  })
}

resource "aws_iam_role_policy_attachment" "vpc" {
  role       = aws_iam_role.lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaVPCAccessExecutionRole"
}

resource "aws_iam_role_policy" "custom" {
  name = "${var.function_name}-custom"
  role = aws_iam_role.lambda.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      length(var.secret_arns) > 0 ? [{
        Effect   = "Allow"; Action = ["secretsmanager:GetSecretValue"]; Resource = var.secret_arns
      }] : [],
      length(var.ssm_param_arns) > 0 ? [{
        Effect   = "Allow"; Action = ["ssm:GetParameter", "ssm:PutParameter"]; Resource = var.ssm_param_arns
      }] : [],
      var.sqs_trigger_arn != "" ? [{
        Effect   = "Allow"
        Action   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
        Resource = [var.sqs_trigger_arn]
      }] : [],
    )
  })
}

resource "aws_lambda_function" "this" {
  filename         = data.archive_file.zip.output_path
  source_code_hash = data.archive_file.zip.output_base64sha256
  function_name    = var.function_name
  role             = aws_iam_role.lambda.arn
  handler          = var.handler
  runtime          = "python3.12"
  memory_size      = var.memory_size
  timeout          = var.timeout
  vpc_config {
    subnet_ids         = var.subnet_ids
    security_group_ids = var.security_group_ids
  }
  environment { variables = var.environment_vars }
  tracing_config { mode = "Active" }
}

resource "aws_lambda_event_source_mapping" "sqs" {
  count            = var.sqs_trigger_arn != "" ? 1 : 0
  event_source_arn = var.sqs_trigger_arn
  function_name    = aws_lambda_function.this.arn
  batch_size       = 5
}

resource "aws_cloudwatch_log_group" "lambda" {
  name              = "/aws/lambda/${var.function_name}"
  retention_in_days = 14
}
