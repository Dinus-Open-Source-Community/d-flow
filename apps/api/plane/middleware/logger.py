# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import logging
import time

# Django imports
from django.http import HttpRequest

# Third party imports
from rest_framework.request import Request

# Module imports
from plane.ext.local_storage.storage import DOWNLOAD_ENDPOINT_PATH, UPLOAD_ENDPOINT_PATH
from plane.utils.ip_address import get_client_ip
from plane.utils.exception_logger import log_exception
from plane.bgtasks.logger_task import process_logs

api_logger = logging.getLogger("plane.api.request")

# Longest request or response body, in characters, kept in an API activity log
MAX_LOGGED_BODY_LENGTH = 10 * 1024
TRUNCATION_MARKER = "... [truncated]"


class RequestLoggerMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def _should_log_route(self, request: Request | HttpRequest) -> bool:
        """
        Determines whether a route should be logged based on the request and status code.
        """
        # Don't log health checks
        if request.path == "/" and request.method == "GET":
            return False
        return True

    def __call__(self, request):
        # get the start time
        start_time = time.time()

        # Get the response
        response = self.get_response(request)

        # calculate the duration
        duration = time.time() - start_time

        # Check if logging is required
        log_true = self._should_log_route(request=request)

        # If logging is not required, return the response
        if not log_true:
            return response

        user_id = (
            request.user.id if getattr(request, "user") and getattr(request.user, "is_authenticated", False) else None
        )

        user_agent = request.META.get("HTTP_USER_AGENT", "")

        # Avoid logging signed local-fs download tokens from query strings
        logged_path = request.path if request.path == DOWNLOAD_ENDPOINT_PATH else request.get_full_path()

        # Log the request information
        api_logger.info(
            f"{request.method} {logged_path} {response.status_code}",
            extra={
                "path": request.path,
                "method": request.method,
                "status_code": response.status_code,
                "duration_ms": int(duration * 1000),
                "remote_addr": get_client_ip(request),
                "user_agent": user_agent,
                "user_id": user_id,
            },
        )

        # return the response
        return response


class APITokenLogMiddleware:
    """
    Middleware to log External API requests to PostgreSQL.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (
            request.method == "POST"
            and request.path == UPLOAD_ENDPOINT_PATH
            and (request.content_type or "").startswith("multipart/form-data")
        ):
            return self.get_response(request)

        request_body = request.body
        response = self.get_response(request)
        self.process_request(request, response, request_body)
        return response

    def _safe_decode_body(self, content):
        """
        Safely decodes request/response body content, handling binary data.
        Returns None if content is None, or a string representation of the content.
        """
        # If the content is None, return None
        if content is None:
            return None

        # If the content is an empty bytes object, return None
        if content == b"":
            return None

        # Check if content is binary by looking for common binary file signatures
        if content.startswith(b"\x89PNG") or content.startswith(b"\xff\xd8\xff") or content.startswith(b"%PDF"):
            return "[Binary Content]"

        try:
            decoded = content.decode("utf-8")
        except UnicodeDecodeError:
            return "[Could not decode content]"

        if len(decoded) > MAX_LOGGED_BODY_LENGTH:
            return decoded[:MAX_LOGGED_BODY_LENGTH] + TRUNCATION_MARKER
        return decoded

    # Headers whose values must never be persisted in plaintext logs
    SENSITIVE_HEADERS = frozenset({"x-api-key", "authorization", "cookie"})

    def _redacted_headers(self, request):
        """
        Returns the request headers as a string with sensitive values redacted,
        so that credentials such as the API key are never stored in plaintext.
        """
        redacted = {
            key: ("[REDACTED]" if key.lower() in self.SENSITIVE_HEADERS else value)
            for key, value in request.headers.items()
        }
        return str(redacted)

    def process_request(self, request, response, request_body):
        token_identifier = getattr(request, "api_token_id", None)

        # Only log requests that authenticated with an API key (marked by APIKeyAuthentication)
        if not token_identifier or not getattr(request, "api_key_authenticated", False):
            return

        try:
            log_data = {
                # Store the authenticated APIToken's non-secret UUID so logs can be
                # correlated to a token without ever hashing or persisting the raw key.
                "token_identifier": str(token_identifier),
                "path": request.path,
                "method": request.method,
                "query_params": request.META.get("QUERY_STRING", ""),
                "headers": self._redacted_headers(request),
                "body": self._safe_decode_body(request_body) if request_body else None,
                "response_body": self._safe_decode_body(response.content) if response.content else None,
                "response_code": response.status_code,
                "ip_address": get_client_ip(request=request),
                "user_agent": request.META.get("HTTP_USER_AGENT", None),
            }

            process_logs.delay(log_data=log_data)

        except Exception as e:
            log_exception(e)

        return None
