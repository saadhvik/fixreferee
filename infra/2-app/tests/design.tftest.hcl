# Plans against a stand-in provider, so it needs no AWS account and creates nothing.
mock_provider "aws" {
  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }
}

variables {
  email      = "someone@example.com"
  app_folder = "tests/site"
  image_uri  = "000000000000.dkr.ecr.us-east-1.amazonaws.com/fixreferee-monthly@sha256:0000000000000000000000000000000000000000000000000000000000000000"
}

run "the_design_keeps_its_promises" {
  command = plan

  assert {
    condition     = alltrue([for b in aws_s3_bucket_public_access_block.all : b.block_public_policy && b.restrict_public_buckets])
    error_message = "Every bucket must be private."
  }

  assert {
    condition     = length(aws_s3_bucket_public_access_block.all) == 3
    error_message = "Every bucket needs a public access block."
  }

  assert {
    condition     = alltrue([for f in aws_lambda_function.step : f.memory_size <= 3008])
    error_message = "A new AWS account cannot give a function more than 3008 MB."
  }

  assert {
    condition     = aws_scheduler_schedule.monthly.target[0].retry_policy[0].maximum_retry_attempts == 0
    error_message = "A failed check must not be tried again by itself."
  }

  assert {
    condition     = aws_scheduler_schedule.monthly.schedule_expression == "cron(0 10 ? * MON *)"
    error_message = "TLC publishes on no fixed day, so the check must run every week."
  }

  assert {
    condition     = aws_scheduler_schedule.watch.schedule_expression == "cron(0 12 * * ? *)" && aws_scheduler_schedule.watch.state == "ENABLED"
    error_message = "Something separate must look every day, or a dead job would go unnoticed."
  }

  assert {
    condition     = aws_lambda_function.watch.image_uri == var.image_uri && aws_lambda_function.watch.image_config[0].command[0] == "watch.watch"
    error_message = "The watcher must run from the same container as the job."
  }

  assert {
    condition     = toset(aws_cloudfront_distribution.site.default_cache_behavior[0].allowed_methods) == toset(["GET", "HEAD"])
    error_message = "Visitors may only read."
  }
}

run "the_app_runs_only_its_own_scripts" {
  command = plan

  assert {
    condition     = can(regex("^default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self';", aws_cloudfront_response_headers_policy.app.security_headers_config[0].content_security_policy[0].content_security_policy))
    error_message = "Only this site's own scripts, styles, pictures and files may load."
  }

  assert {
    condition     = one(aws_cloudfront_distribution.site.origin).origin_path == "/web"
    error_message = "Visitors must get the app."
  }

  assert {
    condition     = toset([for e in aws_cloudfront_distribution.site.custom_error_response : e.response_code]) == toset([404])
    error_message = "A wrong address must say 404."
  }
}

run "one_setting_brings_the_first_site_back" {
  command = plan

  variables {
    live_site = "page"
  }

  assert {
    condition     = one(aws_cloudfront_distribution.site.origin).origin_path == ""
    error_message = "Visitors must get the first page."
  }

  assert {
    condition     = length(aws_cloudfront_distribution.site.default_cache_behavior[0].function_association) == 0
    error_message = "The first page needs no script at CloudFront."
  }

  assert {
    condition     = length(aws_s3_object.page) == 2 && length(aws_s3_object.app) == 2
    error_message = "Switching must not delete either site."
  }
}

run "an_app_that_was_not_built_is_refused" {
  command = plan

  variables {
    app_folder = "tests/nothing"
  }

  expect_failures = [aws_cloudfront_distribution.site]
}

run "an_image_tag_that_can_change_is_refused" {
  command = plan

  variables {
    image_uri = "000000000000.dkr.ecr.us-east-1.amazonaws.com/fixreferee-monthly:latest"
  }

  expect_failures = [var.image_uri]
}
