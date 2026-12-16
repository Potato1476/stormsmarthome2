# ============================================================================
# KHO LOG DÀI HẠN: Alloy → Loki (cloud) → S3
#
# cloud-loki trên EC2 ghi chỉ mục (TSDB) và các khối log nén vào bucket này.
# Xác thực bằng IAM ROLE gắn vào EC2 (instance profile): Loki lấy credential
# tạm thời từ IMDSv2, KHÔNG có access key/secret nào nằm trong file cấu hình.
#
# Vòng đời log: Loki tự xoá theo retention (compactor, 90 ngày). Lifecycle của
# bucket là lưới an toàn (120 ngày) nếu compactor không chạy.
# ============================================================================

data "aws_caller_identity" "current" {}

locals {
  log_bucket_name = "fog-iot-logs-${data.aws_caller_identity.current.account_id}-${var.aws_region}"
}

resource "aws_s3_bucket" "logs" {
  bucket = local.log_bucket_name
  # Đồ án/lab: cho phép terraform destroy xoá cả bucket còn log
  force_destroy = true
  tags          = { Name = "fog-iot-logs", Role = "loki-storage" }
}

# Không bao giờ công khai
resource "aws_s3_bucket_public_access_block" "logs" {
  bucket                  = aws_s3_bucket.logs.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "logs" {
  bucket = aws_s3_bucket.logs.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

# Mã hoá mặc định phía server (SSE-S3, không tốn phí KMS)
resource "aws_s3_bucket_server_side_encryption_configuration" "logs" {
  bucket = aws_s3_bucket.logs.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
    bucket_key_enabled = true
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "logs" {
  bucket = aws_s3_bucket.logs.id

  rule {
    id     = "safety-net-expire"
    status = "Enabled"
    filter {}
    expiration {
      days = 120
    }
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

# Chỉ chấp nhận kết nối TLS
resource "aws_s3_bucket_policy" "logs_tls_only" {
  bucket = aws_s3_bucket.logs.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Sid       = "DenyInsecureTransport"
      Effect    = "Deny"
      Principal = "*"
      Action    = "s3:*"
      Resource  = [aws_s3_bucket.logs.arn, "${aws_s3_bucket.logs.arn}/*"]
      Condition = { Bool = { "aws:SecureTransport" = "false" } }
    }]
  })
  depends_on = [aws_s3_bucket_public_access_block.logs]
}

# ── IAM role cho EC2 (chỉ EC2 được "đóng vai") ───────────────────────────────
resource "aws_iam_role" "cloud_node" {
  name = "fog-cloud-node-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
  tags = { Name = "fog-cloud-node-role" }
}

# Quyền tối thiểu: đọc/ghi/xoá object và liệt kê ĐÚNG bucket log, không gì khác
resource "aws_iam_role_policy" "loki_s3" {
  name = "loki-s3-logs"
  role = aws_iam_role.cloud_node.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "ListLogBucket"
        Effect   = "Allow"
        Action   = ["s3:ListBucket", "s3:GetBucketLocation"]
        Resource = aws_s3_bucket.logs.arn
      },
      {
        Sid      = "ReadWriteLogObjects"
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = "${aws_s3_bucket.logs.arn}/*"
      }
    ]
  })
}

resource "aws_iam_instance_profile" "cloud_node" {
  name = "fog-cloud-node-profile"
  role = aws_iam_role.cloud_node.name
}

output "log_bucket" {
  description = "Bucket S3 chứa log Loki (ghi vào LOKI_S3_BUCKET trong .env.cloud)"
  value       = aws_s3_bucket.logs.bucket
}
