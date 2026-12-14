Python 3.14.3 (tags/v3.14.3:323c59a, Feb  3 2026, 16:04:56) [MSC v.1944 64 bit (AMD64)] on win32
Enter "help" below or click "Help" above for more information.
terraform {
  required_version = ">= 1.6.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.4"
    }
  }
}

provider "aws" {
  region = var.aws_region
}

resource "random_id" "suffix" {
  byte_length = 4
}

resource "aws_s3_bucket" "docs" {
  bucket        = "${var.project_name}-docs-${random_id.suffix.hex}"
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "docs_block" {
  bucket                  = aws_s3_bucket.docs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_dynamodb_table" "audit_log" {
  name         = "${var.project_name}-audit-log"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "fileKey"

  attribute {
    name = "fileKey"
    type = "S"
  }
}

data "aws_iam_policy_document" "lambda_assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "processor_role" {
  name               = "${var.project_name}-processor-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_assume.json
}

data "aws_iam_policy_document" "processor_policy" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.docs.arn}/*"]
  }
  statement {
    actions   = ["dynamodb:PutItem"]
    resources = [aws_dynamodb_table.audit_log.arn]
  }
  statement {
    actions = [
      "logs:CreateLogGroup",
      "logs:CreateLogStream",
      "logs:PutLogEvents"
    ]
    resources = ["arn:aws:logs:*:*:*"]
  }
}

resource "aws_iam_role_policy" "processor_inline" {
  name   = "${var.project_name}-processor-policy"
  role   = aws_iam_role.processor_role.id
  policy = data.aws_iam_policy_document.processor_policy.json
}

... data "archive_file" "lambda_zip" {
...   type        = "zip"
...   source_file = "${path.module}/../src/handler.py"
...   output_path = "${path.module}/lambda.zip"
... }
... 
... resource "aws_lambda_function" "doc_processor" {
...   filename         = data.archive_file.lambda_zip.output_path
...   source_code_hash = data.archive_file.lambda_zip.output_base64sha256
...   function_name    = "${var.project_name}-doc-processor"
...   role             = aws_iam_role.processor_role.arn
...   handler          = "handler.lambda_handler"
...   runtime          = "python3.12"
...   timeout          = 15
... 
...   environment {
...     variables = {
...       AUDIT_TABLE = aws_dynamodb_table.audit_log.name
...     }
...   }
... }
... 
... resource "aws_lambda_permission" "allow_s3" {
...   statement_id  = "AllowS3Invoke"
...   action        = "lambda:InvokeFunction"
...   function_name = aws_lambda_function.doc_processor.function_name
...   principal     = "s3.amazonaws.com"
...   source_arn    = aws_s3_bucket.docs.arn
... }
... 
... resource "aws_s3_bucket_notification" "on_upload" {
...   bucket = aws_s3_bucket.docs.id
... 
...   lambda_function {
...     lambda_function_arn = aws_lambda_function.doc_processor.arn
...     events              = ["s3:ObjectCreated:*"]
...   }
... 
...   depends_on = [aws_lambda_permission.allow_s3]
