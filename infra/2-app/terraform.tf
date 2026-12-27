terraform {
  required_version = ">= 1.11"

  # The bucket comes from 1-first: terraform init -backend-config="bucket=NAME"
  backend "s3" {
    key          = "app.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}
