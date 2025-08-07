# locals.tf - Local Values and Common Tags
locals {
  common_tags = {
    Project     = var.project_name
    Environment = var.environment
    ManagedBy   = "Terraform"
    Owner       = "DevOps Team"
    CreatedDate = formatdate("YYYY-MM-DD", timestamp())
  }

  # Environment-specific configurations
  environment_config = {
    development = {
      monitoring_enabled = false
      backup_retention   = 3
      log_retention     = 7
    }
    staging = {
      monitoring_enabled = true
      backup_retention   = 7
      log_retention     = 14
    }
    production = {
      monitoring_enabled = true
      backup_retention   = 30
      log_retention     = 90
    }
  }

  # Get current environment configuration
  current_env = local.environment_config[var.environment]
}
