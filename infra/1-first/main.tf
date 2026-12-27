# The budget alarm comes before anything that can cost money: everything else here waits for it.
resource "aws_budgets_budget" "monthly" {
  name         = "fixreferee-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  dynamic "notification" {
    for_each = {
      early    = { threshold = 20, type = "ACTUAL" }
      half     = { threshold = 50, type = "ACTUAL" }
      full     = { threshold = 100, type = "ACTUAL" }
      forecast = { threshold = 100, type = "FORECASTED" }
    }

    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = notification.value.threshold
      threshold_type             = "PERCENTAGE"
      notification_type          = notification.value.type
      subscriber_email_addresses = [var.email]
    }
  }
}

# Holds the container that the Lambda functions run.
resource "aws_ecr_repository" "monthly" {
  name                 = "fixreferee-monthly"
  image_tag_mutability = "IMMUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }

  depends_on = [aws_budgets_budget.monthly]
}

resource "aws_ecr_lifecycle_policy" "monthly" {
  repository = aws_ecr_repository.monthly.name
  policy = jsonencode({
    rules = [{
      rulePriority = 1
      description  = "Keep the two newest images"
      selection    = { tagStatus = "any", countType = "imageCountMoreThan", countNumber = 2 }
      action       = { type = "expire" }
    }]
  })
}

# Terraform's own record of what 2-app created.
resource "aws_s3_bucket" "state" {
  bucket_prefix = "fixreferee-state-"
  depends_on    = [aws_budgets_budget.monthly]
}

resource "aws_s3_bucket_versioning" "state" {
  bucket = aws_s3_bucket.state.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_public_access_block" "state" {
  bucket                  = aws_s3_bucket.state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
