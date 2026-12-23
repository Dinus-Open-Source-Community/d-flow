# Copyright (c) 2026-present Doscom (Dinus Open Source Community) and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Signed upload and download endpoints for ``STORAGE_MODE=local-fs``."""

import os

from django.conf import settings
from django.core import signing
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, HttpResponse, HttpResponseNotAllowed, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .storage import (
    build_content_disposition,
    get_local_storage_root,
    is_local_fs_storage_enabled,
    resolve_storage_path,
    verify_download_token,
    verify_upload_token,
    write_chunks_atomically,
)

# Overhead headroom for multipart/form-data boundaries and fields around the uploaded file.
_MULTIPART_OVERHEAD_BYTES = 64 * 1024


@csrf_exempt
def local_storage_upload(request):
    """Accept a presigned multipart POST upload and persist it under ``LOCAL_STORAGE_ROOT``."""
    if not is_local_fs_storage_enabled():
        return JsonResponse({"error": "Local filesystem storage is not enabled."}, status=404)

    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    content_length_raw = request.META.get("CONTENT_LENGTH")
    if content_length_raw:
        try:
            content_length = int(content_length_raw)
        except ValueError:
            return JsonResponse({"error": "Invalid Content-Length header."}, status=400)
        hard_limit = max(int(getattr(settings, "FILE_SIZE_LIMIT", 5242880)), 1) + _MULTIPART_OVERHEAD_BYTES
        if content_length > hard_limit:
            return JsonResponse({"error": "Uploaded file exceeds maximum allowed size."}, status=413)

    token = request.POST.get("token", "")
    try:
        payload = verify_upload_token(token)
    except signing.SignatureExpired:
        return JsonResponse({"error": "Upload token has expired."}, status=403)
    except (signing.BadSignature, SuspiciousFileOperation):
        return JsonResponse({"error": "Invalid upload token."}, status=403)

    posted_key = request.POST.get("key")
    if posted_key is not None and posted_key != payload["k"]:
        return JsonResponse({"error": "Upload key does not match signed token."}, status=403)

    expected_content_type = payload.get("ct") or ""
    posted_content_type = request.POST.get("Content-Type")
    if expected_content_type and posted_content_type and posted_content_type != expected_content_type:
        return JsonResponse({"error": "Content-Type does not match signed token."}, status=400)

    uploaded_file = request.FILES.get("file")
    if uploaded_file is None:
        return JsonResponse({"error": "Missing file upload."}, status=400)

    max_size = int(payload["ms"])
    if uploaded_file.size is not None:
        if uploaded_file.size < 1:
            return JsonResponse({"error": "Uploaded file cannot be empty."}, status=400)
        if uploaded_file.size > max_size:
            return JsonResponse({"error": "Uploaded file exceeds maximum allowed size."}, status=413)

    try:
        target_path = resolve_storage_path(get_local_storage_root(), payload["k"])
    except SuspiciousFileOperation:
        return JsonResponse({"error": "Invalid object key."}, status=400)

    try:
        bytes_written = write_chunks_atomically(target_path, uploaded_file.chunks(), max_size=max_size)
    except ValueError:
        return JsonResponse({"error": "Uploaded file exceeds maximum allowed size."}, status=413)

    if bytes_written < 1:
        try:
            os.unlink(target_path)
        except OSError:
            pass
        return JsonResponse({"error": "Uploaded file cannot be empty."}, status=400)

    return HttpResponse(status=204)


def local_storage_download(request):
    """Stream an object from ``LOCAL_STORAGE_ROOT`` after validating its signed download token."""
    if not is_local_fs_storage_enabled():
        return JsonResponse({"error": "Local filesystem storage is not enabled."}, status=404)

    if request.method not in ("GET", "HEAD"):
        return HttpResponseNotAllowed(["GET", "HEAD"])

    token = request.GET.get("token", "")
    try:
        payload = verify_download_token(token)
    except signing.SignatureExpired:
        return JsonResponse({"error": "Download token has expired."}, status=403)
    except (signing.BadSignature, SuspiciousFileOperation):
        return JsonResponse({"error": "Invalid download token."}, status=403)

    try:
        target_path = resolve_storage_path(get_local_storage_root(), payload["k"])
    except SuspiciousFileOperation:
        return JsonResponse({"error": "Invalid object key."}, status=400)

    if not os.path.isfile(target_path):
        return JsonResponse({"error": "Object not found."}, status=404)

    # Defense in depth: re-check INLINE_SAFE_MIME_TYPES at serving time.
    disposition = payload.get("d", "attachment")
    raw_content_type = payload.get("ct") or ""
    content_type = raw_content_type.split(";")[0].strip().lower()
    if disposition == "inline" and content_type in settings.INLINE_SAFE_MIME_TYPES:
        served_disposition = "inline"
        served_content_type = content_type
    else:
        served_disposition = "attachment"
        served_content_type = content_type or "application/octet-stream"

    filename = payload.get("fn") or os.path.basename(target_path)
    file_handle = open(target_path, "rb")
    response = FileResponse(file_handle, content_type=served_content_type)
    response["Content-Disposition"] = build_content_disposition(served_disposition, filename)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, max-age=300" if served_disposition == "inline" else "private, no-store"
    return response
