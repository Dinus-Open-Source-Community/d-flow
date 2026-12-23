# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.core.exceptions import RequestDataTooBig
from django.http import JsonResponse


from plane.ext.local_storage.storage import UPLOAD_ENDPOINT_PATH


class RequestBodySizeLimitMiddleware:
    """
    Middleware to catch RequestDataTooBig exceptions and return
    413 Request Entity Too Large instead of 400 Bad Request.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Local-fs multipart uploads stream request.FILES and enforce their signed
        # max_size limit directly so multipart framing overhead does not trigger a false 413.
        if (
            request.method == "POST"
            and request.path == UPLOAD_ENDPOINT_PATH
            and (request.content_type or "").startswith("multipart/form-data")
        ):
            return self.get_response(request)

        try:
            _ = request.body
        except RequestDataTooBig:
            return JsonResponse(
                {
                    "error": "REQUEST_BODY_TOO_LARGE",
                    "detail": "The size of the request body exceeds the maximum allowed size.",
                },
                status=413,
            )

        # If body size is OK, continue with the request
        return self.get_response(request)
