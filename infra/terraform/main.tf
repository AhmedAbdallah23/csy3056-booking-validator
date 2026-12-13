# Environment configuration as code (same idea as the Week 9 Terraform lab).
#
# One declarative definition produces the settings file for every
# environment, so dev / test / staging / prod can't drift apart by hand.
# The SAME Docker image is then started with a different env file:
#
#   docker run --rm --env-file envs/staging.env clinicslot:<tag>
#
# This only uses the local provider - no cloud resources, no cost.
# See examples/aws_ec2.tf.example for how a hosted version could look.

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
  }
}

resource "local_file" "env_config" {
  for_each = var.environments

  filename = "${path.module}/../../envs/${each.key}.env"
  content = templatefile("${path.module}/env.tpl", {
    environment     = each.key
    app_version     = var.app_version
    log_level       = each.value.log_level
    saturday_clinic = each.value.saturday_clinic
    alert_rate      = each.value.alert_rejection_rate
  })
  file_permission = "0644"
}
