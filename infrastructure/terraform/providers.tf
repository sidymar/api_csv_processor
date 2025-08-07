# infrastructure/terraform/providers.tf
terraform {
  required_version = ">= 1.6"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.4"
    }
  }

  # Backend configuration for remote state (uncomment and configure for production)
  # backend "s3" {
  #   # Configure these values in backend.hcl or via CLI
  #   bucket = "your-terraform-state-bucket"
  #   key    = "trips-pipeline/terraform.tfstate"
  #   region = "us-east-1"
  #
  #   # Optional: Enable state locking
  #   dynamodb_table = "terraform-state-locks"
  #   encrypt        = true
  # }
}

# Configure the AWS Provider
provider "aws" {
  region = var.aws_region

  # Default tags applied to all resources
  default_tags {
    tags = local.common_tags
  }
}

# Random provider for generating unique names
provider "random" {
  # No configuration needed
}