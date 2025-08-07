# redis-s3.tf - ElastiCache Redis and S3 Configuration

# Random suffix for unique bucket names
resource "random_string" "bucket_suffix" {
  length  = 8
  special = false
  upper   = false
}

resource "random_string" "backup_bucket_suffix" {
  length  = 8
  special = false
  upper   = false
}

# ============================================================================
# ELASTICACHE REDIS CONFIGURATION
# ============================================================================

# ElastiCache Subnet Group
resource "aws_elasticache_subnet_group" "trips_redis_subnet_group" {
  name       = "${var.project_name}-redis-subnet-group"
  subnet_ids = aws_subnet.private_subnets[*].id

  tags = {
    Name        = "${var.project_name}-redis-subnet-group"
    Environment = var.environment
  }
}

# ElastiCache Parameter Group
resource "aws_elasticache_parameter_group" "trips_redis_params" {
  family = "redis7.x"
  name   = "${var.project_name}-redis-params"

  parameter {
    name  = "maxmemory-policy"
    value = "allkeys-lru"
  }

  parameter {
    name  = "timeout"
    value = "300"
  }

  parameter {
    name  = "tcp-keepalive"
    value = "300"
  }

  tags = {
    Name        = "${var.project_name}-redis-params"
    Environment = var.environment
  }
}

# CloudWatch Log Group for Redis
resource "aws_cloudwatch_log_group" "redis_slow_logs" {
  name              = "/aws/elasticache/redis/${var.project_name}"
  retention_in_days = 7

  tags = {
    Name        = "${var.project_name}-redis-logs"
    Environment = var.environment
  }
}

# SNS Topic for Redis Notifications
resource "aws_sns_topic" "redis_notifications" {
  name = "${var.project_name}-redis-notifications"

  tags = {
    Name        = "${var.project_name}-redis-notifications"
    Environment = var.environment
  }
}

# ElastiCache Replication Group
resource "aws_elasticache_replication_group" "trips_redis" {
  replication_group_id         = "${var.project_name}-redis"
  description                  = "Redis cluster for ${var.project_name}"

  # Redis Configuration
  port                         = 6379
  parameter_group_name         = aws_elasticache_parameter_group.trips_redis_params.name
  node_type                    = var.redis_node_type
  engine_version               = "7.0"

  # Cluster Configuration
  num_cache_clusters           = var.redis_num_cache_nodes

  # Network Configuration
  subnet_group_name            = aws_elasticache_subnet_group.trips_redis_subnet_group.name
  security_group_ids           = [aws_security_group.redis_sg.id]

  # Security
  at_rest_encryption_enabled   = true
  transit_encryption_enabled   = true
  auth_token                   = var.redis_auth_token

  # Backup Configuration
  snapshot_retention_limit     = var.redis_snapshot_retention_limit
  snapshot_window              = "03:00-05:00"
  maintenance_window           = "sun:05:00-sun:07:00"

  # Automatic Failover (Multi-AZ)
  automatic_failover_enabled   = var.environment == "production" ? true : false
  multi_az_enabled            = var.environment == "production" ? true : false

  # Notifications
  notification_topic_arn       = aws_sns_topic.redis_notifications.arn

  # Log Configuration
  log_delivery_configuration {
    destination      = aws_cloudwatch_log_group.redis_slow_logs.name
    destination_type = "cloudwatch-logs"
    log_format       = "text"
    log_type         = "slow-log"
  }

  tags = {
    Name        = "${var.project_name}-redis"
    Environment = var.environment
  }
}

# ============================================================================
# CLOUDWATCH ALARMS FOR REDIS
# ============================================================================

resource "aws_cloudwatch_metric_alarm" "redis_cpu_utilization" {
  alarm_name          = "${var.project_name}-redis-cpu-utilization"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = "2"
  metric_name         = "CPUUtilization"
  namespace           = "AWS/ElastiCache"
  period              = "120"
  statistic           = "Average"
  threshold           = "80"
  alarm_description   = "This metric monitors redis cpu utilization"
  alarm_actions       = [aws_sns_topic.redis_notifications.arn]

  dimensions = {
    CacheClusterId = aws_elasticache_replication_group.trips_redis.replication_group_id
  }

  tags = {
    Name        = "${var.project_name}-redis-cpu-alarm"
    Environment = var.environment
  }
}

resource "aws_cloudwatch_metric_alarm" "redis_memory_utilization" {
  alarm_name          = "${var.project_name}-redis-memory-utilization"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = "2"
  metric_name         = "DatabaseMemoryUsagePercentage"
  namespace           = "AWS/ElastiCache"
  period              = "120"
  statistic           = "Average"
  threshold           = "80"
  alarm_description   = "This metric monitors redis memory utilization"
  alarm_actions       = [aws_sns_topic.redis_notifications.arn]

  dimensions = {
    CacheClusterId = aws_elasticache_replication_group.trips_redis.replication_group_id
  }

  tags = {
    Name        = "${var.project_name}-redis-memory-alarm"
    Environment = var.environment
  }
}

# ============================================================================
# S3 CONFIGURATION
# ============================================================================

# S3 Bucket for File Uploads
resource "aws_s3_bucket" "trips_uploads" {
  bucket = "${var.project_name}-uploads-${random_string.bucket_suffix.result}"

  tags = {
    Name        = "${var.project_name}-uploads"
    Environment = var.environment
  }
}

# S3 Bucket Versioning
resource "aws_s3_bucket_versioning" "trips_uploads_versioning" {
  bucket = aws_s3_bucket.trips_uploads.id
  versioning_configuration {
    status = "Enabled"
  }
}

# S3 Bucket Encryption
resource "aws_s3_bucket_server_side_encryption_configuration" "trips_uploads_encryption" {
  bucket = aws_s3_bucket.trips_uploads.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true
  }
}

# S3 Bucket Public Access Block
resource "aws_s3_bucket_public_access_block" "trips_uploads_pab" {
  bucket = aws_s3_bucket.trips_uploads.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# S3 Bucket Policy for ECS Task Access
resource "aws_s3_bucket_policy" "trips_uploads_policy" {
  bucket = aws_s3_bucket.trips_uploads.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowECSTaskAccess"
        Effect    = "Allow"
        Principal = {
          AWS = aws_iam_role.ecs_task_role.arn
        }
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject"
        ]
        Resource = "${aws_s3_bucket.trips_uploads.arn}/*"
      },
      {
        Sid       = "AllowECSTaskListBucket"
        Effect    = "Allow"
        Principal = {
          AWS = aws_iam_role.ecs_task_role.arn
        }
        Action   = "s3:ListBucket"
        Resource = aws_s3_bucket.trips_uploads.arn
      }
    ]
  })
}

# S3 Bucket Lifecycle Configuration
resource "aws_s3_bucket_lifecycle_configuration" "trips_uploads_lifecycle" {
  bucket = aws_s3_bucket.trips_uploads.id

  rule {
    id     = "cleanup_old_uploads"
    status = "Enabled"

    filter {
      prefix = ""
    }

    # Delete old upload files after 30 days
    expiration {
      days = 30
    }

    # Delete incomplete multipart uploads after 7 days
    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }

    # Transition to cheaper storage classes
    transition {
      days          = 7
      storage_class = "STANDARD_IA"
    }

    transition {
      days          = 30
      storage_class = "GLACIER"
    }
  }

  rule {
    id     = "cleanup_old_versions"
    status = "Enabled"

    filter {
      prefix = ""
    }

    noncurrent_version_expiration {
      noncurrent_days = 90
    }

    noncurrent_version_transition {
      noncurrent_days = 30
      storage_class   = "STANDARD_IA"
    }
  }
}

# ============================================================================
# S3 BACKUP BUCKET
# ============================================================================

# S3 Bucket for Backups
resource "aws_s3_bucket" "trips_backups" {
  bucket = "${var.project_name}-backups-${random_string.backup_bucket_suffix.result}"

  tags = {
    Name        = "${var.project_name}-backups"
    Environment = var.environment
  }
}

# S3 Backup Bucket Versioning
resource "aws_s3_bucket_versioning" "trips_backups_versioning" {
  bucket = aws_s3_bucket.trips_backups.id
  versioning_configuration {
    status = "Enabled"
  }
}

# S3 Backup Bucket Encryption
resource "aws_s3_bucket_server_side_encryption_configuration" "trips_backups_encryption" {
  bucket = aws_s3_bucket.trips_backups.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true
  }
}

# S3 Backup Bucket Public Access Block
resource "aws_s3_bucket_public_access_block" "trips_backups_pab" {
  bucket = aws_s3_bucket.trips_backups.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# S3 Backup Bucket Lifecycle
resource "aws_s3_bucket_lifecycle_configuration" "trips_backups_lifecycle" {
  bucket = aws_s3_bucket.trips_backups.id

  rule {
    id     = "backup_lifecycle"
    status = "Enabled"

    filter {
      prefix = ""
    }

    # Keep daily backups for 30 days
    transition {
      days          = 30
      storage_class = "STANDARD_IA"
    }

    # Move to Glacier after 90 days
    transition {
      days          = 90
      storage_class = "GLACIER"
    }

    # Move to Deep Archive after 1 year
    transition {
      days          = 365
      storage_class = "DEEP_ARCHIVE"
    }

    # Delete after 7 years (adjust based on compliance requirements)
    expiration {
      days = 2555  # 7 years
    }
  }
}

# ============================================================================
# OUTPUTS FOR REDIS AND S3
# ============================================================================

output "redis_primary_endpoint" {
  description = "Redis primary endpoint"
  value       = aws_elasticache_replication_group.trips_redis.primary_endpoint_address
  sensitive   = true
}

output "s3_uploads_bucket_name" {
  description = "S3 uploads bucket name"
  value       = aws_s3_bucket.trips_uploads.bucket
}

output "s3_backups_bucket_name" {
  description = "S3 backups bucket name"
  value       = aws_s3_bucket.trips_backups.bucket
}