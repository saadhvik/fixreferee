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

variable "live_site" {
  description = "Which site visitors get: \"app\" (web/dist) or \"page\" (the first one-page site, in site/)."
  type        = string
  default     = "app"

  validation {
    condition     = contains(["app", "page"], var.live_site)
    error_message = "live_site must be app or page."
  }
}

variable "app_folder" {
  description = "The built web app. Make it with: npm run build, in web/."
  type        = string
  default     = "../../web/dist"
}

variable "schedule_enabled" {
  description = "Set to false to stop the monthly check without removing anything."
  type        = bool
  default     = true
}
