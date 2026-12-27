variable "email" {
  description = "Where the budget alerts go."
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^[^@ ]+@[^@ ]+$", var.email))
    error_message = "email must be an email address."
  }
}

variable "monthly_budget_usd" {
  description = "The monthly spend that triggers the full-budget alert. An alert does not stop spending."
  type        = number
  default     = 5

  validation {
    condition     = var.monthly_budget_usd > 0 && var.monthly_budget_usd <= 25
    error_message = "monthly_budget_usd must be above 0 and at most 25."
  }
}
