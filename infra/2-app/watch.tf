# If the weekly check stops, nothing would say so. This looks once a day, on its own schedule and role.

resource "aws_iam_role" "watch" {
  name               = "fixreferee-watch"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

data "aws_iam_policy_document" "watch" {
  statement {
    actions   = ["states:ListExecutions"]
    resources = [aws_sfn_state_machine.monthly.arn]
  }

  statement {
    actions   = ["sns:Publish"]
    resources = [aws_sns_topic.result.arn]
  }

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.watch.arn}:*"]
  }
}

resource "aws_iam_role_policy" "watch" {
  name   = "only-what-it-needs"
  role   = aws_iam_role.watch.id
  policy = data.aws_iam_policy_document.watch.json
}

resource "aws_cloudwatch_log_group" "watch" {
  name              = "/aws/lambda/fixreferee-watch"
  retention_in_days = 30
}

resource "aws_lambda_function" "watch" {
  function_name = "fixreferee-watch"
  role          = aws_iam_role.watch.arn
  package_type  = "Image"
  image_uri     = var.image_uri
  architectures = ["x86_64"]
  memory_size   = 256
  timeout       = 60

  image_config {
    command = ["watch.watch"]
  }

  environment {
    variables = {
      JOB   = aws_sfn_state_machine.monthly.arn
      TOPIC = aws_sns_topic.result.arn
    }
  }

  depends_on = [aws_cloudwatch_log_group.watch, aws_iam_role_policy.watch]
}

resource "aws_iam_role" "watch_schedule" {
  name               = "fixreferee-watch-schedule"
  assume_role_policy = data.aws_iam_policy_document.scheduler_trust.json
}

data "aws_iam_policy_document" "watch_schedule" {
  statement {
    actions   = ["lambda:InvokeFunction"]
    resources = [aws_lambda_function.watch.arn]
  }
}

resource "aws_iam_role_policy" "watch_schedule" {
  name   = "start-the-watcher"
  role   = aws_iam_role.watch_schedule.id
  policy = data.aws_iam_policy_document.watch_schedule.json
}

# At noon, two hours after Monday's run starts. A run may take up to two hours.
resource "aws_scheduler_schedule" "watch" {
  name                         = "fixreferee-watch"
  description                  = "Every day"
  schedule_expression          = "cron(0 12 * * ? *)"
  schedule_expression_timezone = "America/New_York"
  state                        = var.schedule_enabled ? "ENABLED" : "DISABLED"

  flexible_time_window {
    mode = "OFF"
  }

  target {
    arn      = aws_lambda_function.watch.arn
    role_arn = aws_iam_role.watch_schedule.arn

    retry_policy {
      maximum_retry_attempts = 2
    }
  }
}
