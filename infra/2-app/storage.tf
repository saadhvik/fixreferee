locals {
  buckets = {
    data    = aws_s3_bucket.data
    results = aws_s3_bucket.results
    site    = aws_s3_bucket.site
  }
}

# raw/ holds TLC's files as published, clean/ the query's output, changes/ what moved each month.
# Every raw file is a copy of a public one, so removing the project may empty these buckets.
resource "aws_s3_bucket" "data" {
  bucket_prefix = "fixreferee-data-"
  force_destroy = true
}

# Athena writes its answers here. They are deleted after a week.
resource "aws_s3_bucket" "results" {
  bucket_prefix = "fixreferee-athena-"
  force_destroy = true
}

resource "aws_s3_bucket" "site" {
  bucket_prefix = "fixreferee-site-"
  force_destroy = true
}

# No bucket is public. Visitors reach the site only through CloudFront.
resource "aws_s3_bucket_public_access_block" "all" {
  for_each                = local.buckets
  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# If a raw file were ever overwritten, the original would still be there.
resource "aws_s3_bucket_versioning" "data" {
  bucket = aws_s3_bucket.data.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "data" {
  bucket = aws_s3_bucket.data.id

  rule {
    id     = "drop-replaced-output"
    status = "Enabled"

    filter {
      prefix = "clean/"
    }

    noncurrent_version_expiration {
      noncurrent_days = 7
    }
  }

  rule {
    id     = "drop-broken-uploads"
    status = "Enabled"
    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }

  depends_on = [aws_s3_bucket_versioning.data]
}

resource "aws_s3_bucket_lifecycle_configuration" "results" {
  bucket = aws_s3_bucket.results.id

  rule {
    id     = "drop-old-answers"
    status = "Enabled"
    filter {}

    expiration {
      days = 7
    }
  }
}

# One record per month and kind: fetch, changes or verdict.
resource "aws_dynamodb_table" "records" {
  name         = "fixreferee-records"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "month"
  range_key    = "kind"

  attribute {
    name = "month"
    type = "S"
  }

  attribute {
    name = "kind"
    type = "S"
  }
}
