# Account 426919304018: SCP chi cho phep EC2 o ap-southeast-2 (Sydney)
aws_region    = "ap-southeast-2"
cloud_ami     = "ami-0956c0e8f810294ef"   # Amazon Linux 2023 x86_64 tai ap-southeast-2 (2026-12-14)
key_pair_name = "storm"
your_ip_cidr  = "0.0.0.0/0"   # mở cho mọi IP để demo bảo vệ (2026-12-16) — đóng lại sau demo
cloud_instance_type = "m7i-flex.large"     # Free plan: chi cho loai free-tier; 2 vCPU/8 GB nhu t3.large
