"""Constants for HTTP Request."""

DOMAIN = "http_request"
SERVICE_SEND = "send"
EVENT_RESPONSE = "http_request_response"
METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
MAX_BODY_BYTES = 5 * 1024 * 1024
