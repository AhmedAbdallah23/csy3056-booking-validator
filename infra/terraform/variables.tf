variable "app_version" {
  description = "Release version written into every environment file"
  type        = string
  default     = "1.0.0"
}

variable "environments" {
  description = "Per-environment settings for the booking service"
  type = map(object({
    log_level            = string
    saturday_clinic      = bool
    alert_rejection_rate = number
  }))

  default = {
    # Developers see everything and can try the new Saturday clinic feature
    dev = {
      log_level            = "DEBUG"
      saturday_clinic      = true
      alert_rejection_rate = 0.5
    }
    test = {
      log_level            = "INFO"
      saturday_clinic      = true
      alert_rejection_rate = 0.5
    }
    # Release candidate - should behave like production will after release
    staging = {
      log_level            = "INFO"
      saturday_clinic      = true
      alert_rejection_rate = 0.3
    }
    # Saturday code is deployed but NOT released yet (feature flag off)
    prod = {
      log_level            = "INFO"
      saturday_clinic      = false
      alert_rejection_rate = 0.3
    }
  }
}
