output "site_url" {
  description = "The public site."
  value       = "https://${aws_cloudfront_distribution.site.domain_name}"
}

output "data_bucket" {
  description = "Copy the TLC files already on this computer into raw/ here before the first run."
  value       = aws_s3_bucket.data.bucket
}
