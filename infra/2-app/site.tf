locals {
  site = "${path.module}/../../site"
  pages = {
    "index.html" = "text/html; charset=utf-8"
    "style.css"  = "text/css; charset=utf-8"
  }

  # The web app is only files too. Its own folder in the bucket leaves the first site as it was, so
  # live_site can switch back to it.
  app = fileset("${path.module}/${var.app_folder}", "**")
  types = {
    html = "text/html; charset=utf-8"
    css  = "text/css; charset=utf-8"
    js   = "text/javascript; charset=utf-8"
    json = "application/json"
    svg  = "image/svg+xml"
    png  = "image/png"
  }
  show_app = var.live_site == "app"
}

# Visitors cannot start a job, call a model or run code in AWS: there is nothing to call.
resource "aws_s3_object" "page" {
  for_each      = local.pages
  bucket        = aws_s3_bucket.site.id
  key           = each.key
  source        = "${local.site}/${each.key}"
  source_hash   = filemd5("${local.site}/${each.key}")
  content_type  = each.value
  cache_control = "max-age=300"
}

resource "aws_s3_object" "app" {
  for_each     = local.app
  bucket       = aws_s3_bucket.site.id
  key          = "web/${each.key}"
  source       = "${path.module}/${var.app_folder}/${each.key}"
  source_hash  = filemd5("${path.module}/${var.app_folder}/${each.key}")
  content_type = local.types[regex("[a-z]+$", each.key)]
  # The names of files in assets/ change with their contents, so browsers can keep them.
  cache_control = startswith(each.key, "assets/") ? "public, max-age=31536000, immutable" : "max-age=300"
}

resource "aws_cloudfront_function" "address" {
  name    = "fixreferee-address"
  comment = "Finds the page in a folder"
  runtime = "cloudfront-js-2.0"
  code    = file("${path.module}/address.js")
}

resource "aws_cloudfront_origin_access_control" "site" {
  name                              = "fixreferee-site"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_response_headers_policy" "site" {
  name = "fixreferee-site"

  security_headers_config {
    content_security_policy {
      content_security_policy = "default-src 'none'; style-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
      override                = true
    }

    content_type_options {
      override = true
    }

    referrer_policy {
      referrer_policy = "no-referrer"
      override        = true
    }

    strict_transport_security {
      access_control_max_age_sec = 31536000
      override                   = true
    }
  }
}

# The same as above, but the app's own scripts may run. No script, style, picture or request may come
# from, or go to, anywhere else.
resource "aws_cloudfront_response_headers_policy" "app" {
  name = "fixreferee-app"

  security_headers_config {
    content_security_policy {
      content_security_policy = trimspace(file("${path.module}/content-policy.txt"))
      override                = true
    }

    content_type_options {
      override = true
    }

    referrer_policy {
      referrer_policy = "no-referrer"
      override        = true
    }

    strict_transport_security {
      access_control_max_age_sec = 31536000
      override                   = true
    }
  }
}

data "aws_cloudfront_cache_policy" "optimized" {
  name = "Managed-CachingOptimized"
}

resource "aws_cloudfront_distribution" "site" {
  enabled             = true
  comment             = "fixreferee"
  default_root_object = "index.html"
  price_class         = "PriceClass_100"
  http_version        = "http2and3"
  is_ipv6_enabled     = true

  origin {
    origin_id                = "site"
    domain_name              = aws_s3_bucket.site.bucket_regional_domain_name
    origin_path              = local.show_app ? "/web" : ""
    origin_access_control_id = aws_cloudfront_origin_access_control.site.id
  }

  default_cache_behavior {
    target_origin_id           = "site"
    allowed_methods            = ["GET", "HEAD"]
    cached_methods             = ["GET", "HEAD"]
    viewer_protocol_policy     = "redirect-to-https"
    compress                   = true
    cache_policy_id            = data.aws_cloudfront_cache_policy.optimized.id
    response_headers_policy_id = local.show_app ? aws_cloudfront_response_headers_policy.app.id : aws_cloudfront_response_headers_policy.site.id

    dynamic "function_association" {
      for_each = local.show_app ? [1] : []

      content {
        event_type   = "viewer-request"
        function_arn = aws_cloudfront_function.address.arn
      }
    }
  }

  # S3 answers 403 for a file that isn't there, because CloudFront may not list the bucket.
  dynamic "custom_error_response" {
    for_each = local.show_app ? [403, 404] : []

    content {
      error_code            = custom_error_response.value
      response_code         = 404
      response_page_path    = "/404.html"
      error_caching_min_ttl = 60
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }

  # Visitors are switched over only once every file is in place.
  depends_on = [aws_s3_object.app, aws_s3_object.page]

  lifecycle {
    precondition {
      condition     = !local.show_app || (contains(local.app, "index.html") && contains(local.app, "404.html"))
      error_message = "Build the web app first: npm run build, in web/."
    }
  }
}

data "aws_iam_policy_document" "site" {
  statement {
    actions   = ["s3:GetObject"]
    resources = ["${aws_s3_bucket.site.arn}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudfront.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "AWS:SourceArn"
      values   = [aws_cloudfront_distribution.site.arn]
    }
  }
}

resource "aws_s3_bucket_policy" "site" {
  bucket     = aws_s3_bucket.site.id
  policy     = data.aws_iam_policy_document.site.json
  depends_on = [aws_s3_bucket_public_access_block.all]
}
