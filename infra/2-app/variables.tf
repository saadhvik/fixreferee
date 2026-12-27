variable "email" {
  description = "Where the monthly result goes. AWS asks this address to confirm first."
  type        = string
  sensitive   = true
}

variable "image_uri" {
  description = "The container pushed to the repository from 1-first, by digest."
  type        = string

  validation {
    condition     = can(regex("@sha256:[0-9a-f]{64}$", var.image_uri))
    error_message = "image_uri must end in a digest, so the code that runs cannot change by itself."
  }
}

variable "schedule_enabled" {
  description = "Set to false to stop the monthly check without removing anything."
  type        = bool
  default     = true
}
