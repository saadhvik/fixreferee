output "image_repository" {
  description = "Push the container here before applying 2-app."
  value       = aws_ecr_repository.monthly.repository_url
}

output "state_bucket" {
  description = "Pass this to terraform init in 2-app."
  value       = aws_s3_bucket.state.bucket
}
