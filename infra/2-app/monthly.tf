locals {
  data = aws_s3_bucket.data.arn

  # What each step may do. Nothing here can delete, and only fetch can add a raw file.
  steps = {
    fetch = {
      memory  = 512
      seconds = 330
      disk    = 512
      read    = []
      write   = ["${local.data}/raw/*"]
    }
    detect = {
      memory  = 3008
      seconds = 300
      disk    = 1024
      read    = ["${local.data}/raw/*"]
      write   = ["${local.data}/changes/*"]
    }
    judge = {
      memory  = 3008
      seconds = 600
      disk    = 4096
      read    = ["${local.data}/raw/*"]
      write   = ["${local.data}/clean/*"]
    }
  }
}

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "step" {
  for_each           = local.steps
  name               = "fixreferee-${each.key}"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

data "aws_iam_policy_document" "step" {
  for_each = local.steps

  statement {
    actions   = ["s3:ListBucket"]
    resources = [local.data]

    condition {
      test     = "StringEquals"
      variable = "s3:prefix"
      values   = ["raw/"]
    }
  }

  dynamic "statement" {
    for_each = length(each.value.read) > 0 ? [1] : []

    content {
      actions   = ["s3:GetObject"]
      resources = each.value.read
    }
  }

  statement {
    actions   = ["s3:PutObject", "s3:AbortMultipartUpload"]
    resources = each.value.write
  }

  # Only fetch reads the records, to find a month that was saved but never judged.
  statement {
    actions   = each.key == "fetch" ? ["dynamodb:PutItem", "dynamodb:GetItem"] : ["dynamodb:PutItem"]
    resources = [aws_dynamodb_table.records.arn]
  }

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.step[each.key].arn}:*"]
  }
}

resource "aws_iam_role_policy" "step" {
  for_each = local.steps
  name     = "only-what-it-needs"
  role     = aws_iam_role.step[each.key].id
  policy   = data.aws_iam_policy_document.step[each.key].json
}

resource "aws_cloudwatch_log_group" "step" {
  for_each          = local.steps
  name              = "/aws/lambda/fixreferee-${each.key}"
  retention_in_days = 30
}

# 3,008 MB is the most a new AWS account may give one function. The rehearsal fits inside it.
resource "aws_lambda_function" "step" {
  for_each      = local.steps
  function_name = "fixreferee-${each.key}"
  role          = aws_iam_role.step[each.key].arn
  package_type  = "Image"
  image_uri     = var.image_uri
  architectures = ["x86_64"]
  memory_size   = each.value.memory
  timeout       = each.value.seconds

  image_config {
    command = ["handler.${each.key}"]
  }

  ephemeral_storage {
    size = each.value.disk
  }

  environment {
    variables = {
      BUCKET       = aws_s3_bucket.data.bucket
      TABLE        = aws_dynamodb_table.records.name
      QUERY_MEMORY = "1700MB"  # DuckDB uses the disk for the rest.
      FIRST_MONTH  = "2026-10" # The first month this job judges. Earlier files were uploaded by hand.
    }
  }

  depends_on = [aws_cloudwatch_log_group.step, aws_iam_role_policy.step]
}

resource "aws_sns_topic" "result" {
  name = "fixreferee-result"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.result.arn
  protocol  = "email"
  endpoint  = var.email
}

data "aws_iam_policy_document" "states_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["states.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "states" {
  name               = "fixreferee-states"
  assume_role_policy = data.aws_iam_policy_document.states_trust.json
}

data "aws_iam_policy_document" "states" {
  statement {
    actions   = ["lambda:InvokeFunction"]
    resources = [for f in aws_lambda_function.step : f.arn]
  }

  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.result.arn]
  }
}

resource "aws_iam_role_policy" "states" {
  name   = "run-the-steps"
  role   = aws_iam_role.states.id
  policy = data.aws_iam_policy_document.states.json
}

# fetch has no retry on purpose: if TLC refuses, the run stops and asks for nothing else. Each call
# makes at most one request. It is called again after a pause, until no month is missing.
resource "aws_sfn_state_machine" "monthly" {
  name     = "fixreferee-monthly"
  role_arn = aws_iam_role.states.arn

  definition = jsonencode({
    StartAt        = "Fetch"
    TimeoutSeconds = 7200 # About a year of missing months. The next run carries on.
    States = {
      Fetch = {
        Type     = "Task"
        Resource = aws_lambda_function.step["fetch"].arn
        Catch    = [{ ErrorEquals = ["States.ALL"], ResultPath = "$.error", Next = "TellFailed" }]
        Next     = "WhatHappened"
      }
      WhatHappened = {
        Type = "Choice"
        Choices = [
          { Variable = "$.did", StringEquals = "found", Next = "Detect" },
          { Variable = "$.did", StringEquals = "compared", Next = "Pause" },
          { Variable = "$.did", StringEquals = "replaced", Next = "TellReplaced" },
          { Variable = "$.did", StringEquals = "not_compared", Next = "TellNotCompared" },
          { Variable = "$.did", StringEquals = "late", Next = "TellLate" },
          { Variable = "$.did", StringEquals = "refused", Next = "TellRefused" },
        ]
        Default = "Done" # Nothing is missing, or the next month isn't due yet.
      }
      Pause = {
        Type    = "Wait"
        Seconds = 60
        Next    = "Fetch"
      }
      Detect = {
        Type       = "Task"
        Resource   = aws_lambda_function.step["detect"].arn
        ResultPath = "$.detect"
        Catch      = [{ ErrorEquals = ["States.ALL"], ResultPath = "$.error", Next = "TellFailed" }]
        Next       = "Judge"
      }
      Judge = {
        Type       = "Task"
        Resource   = aws_lambda_function.step["judge"].arn
        ResultPath = "$.judge"
        Catch      = [{ ErrorEquals = ["States.ALL"], ResultPath = "$.error", Next = "TellFailed" }]
        Next       = "TellResult"
      }
      TellResult = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.result.arn
          Subject     = "FixReferee: new TLC file checked"
          "Message.$" = "States.Format('{}: {} changes found. Verdict on the query in use: {}.', $.month, $.detect.count, $.judge.verdict)"
        }
        ResultPath = "$.told"
        Next       = "Pause"
      }
      # A person decides what to do. The saved file stays as it is.
      TellReplaced = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.result.arn
          Subject     = "FixReferee: TLC replaced a file"
          "Message.$" = "States.Format('TLC has changed its file for {}. Nothing was downloaded or replaced. See the runbook.', $.month)"
        }
        ResultPath = "$.told"
        Next       = "Pause"
      }
      # Loading new months goes on.
      TellNotCompared = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.result.arn
          Subject     = "FixReferee: could not compare a file"
          "Message.$" = "States.Format('I could not check whether TLC changed {}: {}. New months still load.', $.month, $.why)"
        }
        ResultPath = "$.told"
        Next       = "Pause"
      }
      TellLate = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.result.arn
          Subject     = "FixReferee: a TLC file is late"
          "Message.$" = "States.Format('{} is not available (HTTP {}), and it is later than usual. TLC may not have published it, or may have refused. Nothing else was requested.', $.month, $.status)"
        }
        End = true
      }
      TellRefused = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.result.arn
          Subject     = "FixReferee: TLC refused a request"
          "Message.$" = "States.Format('TLC refused to say whether {} has changed (HTTP {}). We hold that file, so it was published. Nothing else was requested.', $.month, $.status)"
        }
        End = true
      }
      Done = { Type = "Succeed" }
      TellFailed = {
        Type     = "Task"
        Resource = "arn:aws:states:::sns:publish"
        Parameters = {
          TopicArn    = aws_sns_topic.result.arn
          Subject     = "FixReferee: the check failed"
          "Message.$" = "States.JsonToString($.error)"
        }
        Next = "Failed"
      }
      Failed = { Type = "Fail" }
    }
  })
}

data "aws_iam_policy_document" "scheduler_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["scheduler.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "scheduler" {
  name               = "fixreferee-scheduler"
  assume_role_policy = data.aws_iam_policy_document.scheduler_trust.json
}

data "aws_iam_policy_document" "scheduler" {
  statement {
    actions   = ["states:StartExecution"]
    resources = [aws_sfn_state_machine.monthly.arn]
  }
}

resource "aws_iam_role_policy" "scheduler" {
  name   = "start-the-check"
  role   = aws_iam_role.scheduler.id
  policy = data.aws_iam_policy_document.scheduler.json
}

resource "aws_scheduler_schedule" "monthly" {
  name                         = "fixreferee-monthly"
  description                  = "Every Monday"
  schedule_expression          = "cron(0 10 ? * MON *)"
  schedule_expression_timezone = "America/New_York"
  state                        = var.schedule_enabled ? "ENABLED" : "DISABLED"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_sfn_state_machine.monthly.arn
    role_arn = aws_iam_role.scheduler.arn

    retry_policy {
      maximum_retry_attempts = 0
    }
  }
}
