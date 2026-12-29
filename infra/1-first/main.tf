# The budget alarm comes before anything that can cost money: everything else here waits for it.
resource "aws_budgets_budget" "monthly" {
  name         = "fixreferee-monthly"
  budget_type  = "COST"
  limit_amount = tostring(var.monthly_budget_usd)
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  # Count what is really used. Otherwise credits would hide the spending until they run out.
  cost_types {
    include_credit = false
    include_refund = false
  }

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
  force_delete         = true # The image can be rebuilt, so infra/remove.ps1 may delete it.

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

# Terraform's own record of what 2-app created. Useless once 2-app is gone, so it may be emptied.
resource "aws_s3_bucket" "state" {
  bucket_prefix = "fixreferee-state-"
  force_destroy = true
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
