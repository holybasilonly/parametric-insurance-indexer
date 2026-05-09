variable "function_name"     { type = string }
variable "handler"            { type = string }
variable "source_dir"         { type = string }
variable "memory_size"        { type = number; default = 512 }
variable "timeout"            { type = number; default = 30 }
variable "environment_vars"   { type = map(string); default = {} }
variable "vpc_id"             { type = string }
variable "subnet_ids"         { type = list(string) }
variable "security_group_ids" { type = list(string) }
variable "sqs_trigger_arn"    { type = string; default = "" }
variable "secret_arns"        { type = list(string); default = [] }
variable "ssm_param_arns"     { type = list(string); default = [] }
