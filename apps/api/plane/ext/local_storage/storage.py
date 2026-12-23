# Copyright (c) 2026-present Doscom (Dinus Open Source Community) and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Local filesystem storage backend for single-node DFlow deployments.

Implements the same storage contract as ``plane.settings.storage.S3Storage``
using HMAC-signed expiring upload/download tokens so self-hosted instances can
run without a bundled MinIO/Silo container or external S3 service.
"""

from datetime import datetime, timezone
import hashlib
import mimetypes
import os
import posixpath
import shutil
import tempfile
import time
import uuid
from urllib.parse import quote, urlencode, urlparse

from django.conf import settings
from django.core import signing
from django.core.exceptions import SuspiciousFileOperation
from django.core.files.storage import FileSystemStorage

from plane.utils.exception_logger import log_exception

UPLOAD_SIGNING_SALT = "dflow.local_storage.upload"
DOWNLOAD_SIGNING_SALT = "dflow.local_storage.download"
UPLOAD_ENDPOINT_PATH = "/api/local-storage/upload/"
DOWNLOAD_ENDPOINT_PATH = "/api/local-storage/download/"
MAX_TOKEN_FILENAME_LENGTH = 150
_COPY_CHUNK_SIZE = 64 * 1024


def is_local_fs_storage_enabled() -> bool:
    """Return True when ``STORAGE_MODE=local-fs`` is active."""
    mode = os.environ.get("STORAGE_MODE")
    if mode is not None and mode.strip() != "":
        return mode.strip().lower() == "local-fs"
    return bool(getattr(settings, "USE_LOCAL_FS_STORAGE", False))


def get_local_storage_root() -> str:
    """Return the absolute directory where ``local-fs`` objects are stored."""
    env_root = os.environ.get("LOCAL_STORAGE_ROOT", "").strip()
    if env_root:
        return os.path.abspath(env_root)
    return os.path.abspath(getattr(settings, "LOCAL_STORAGE_ROOT", os.path.join(settings.BASE_DIR, "uploads")))


def normalize_object_name(object_name) -> str:
    """Validate and normalize an object key as a safe relative POSIX path."""
    raw = str(object_name or "").strip()
    if not raw:
        raise SuspiciousFileOperation("Object name cannot be empty.")
    if "\x00" in raw or "\\" in raw:
        raise SuspiciousFileOperation(f"Invalid characters in object name: {raw!r}")

    stripped = raw.lstrip("/")
    if not stripped:
        raise SuspiciousFileOperation("Object name cannot be empty.")

    parts = stripped.split("/")
    for part in parts:
        if part in ("", ".", ".."):
            raise SuspiciousFileOperation(f"Path traversal or empty segment in object name: {raw!r}")

    normalized = posixpath.normpath(stripped)
    if normalized.startswith("/") or normalized in (".", "..") or normalized.startswith("../"):
        raise SuspiciousFileOperation(f"Unsafe object name: {raw!r}")
    return normalized


def resolve_storage_path(base_root: str, object_name) -> str:
    """Resolve *object_name* inside *base_root* and reject traversal/symlink escapes."""
    normalized = normalize_object_name(object_name)
    root_real = os.path.realpath(base_root)
    candidate = os.path.realpath(os.path.join(root_real, *normalized.split("/")))
    try:
        common = os.path.commonpath([root_real, candidate])
    except ValueError as exc:
        raise SuspiciousFileOperation(f"Object path escapes storage root: {object_name!r}") from exc
    if common != root_real or candidate == root_real:
        raise SuspiciousFileOperation(f"Object path escapes storage root: {object_name!r}")
    return candidate


def truncate_token_filename(filename: str | None) -> str:
    """Bound filename length in signed tokens so URLs always fit ``URLField(max_length=800)``."""
    if not isinstance(filename, str) or not filename:
        return ""
    cleaned = filename.replace("\r", "").replace("\n", "").replace("\x00", "").strip()
    if len(cleaned) <= MAX_TOKEN_FILENAME_LENGTH:
        return cleaned
    stem, ext = os.path.splitext(cleaned)
    if len(ext) > 16:
        ext = ext[:16]
    keep = max(1, MAX_TOKEN_FILENAME_LENGTH - len(ext))
    return f"{stem[:keep]}{ext}"


def build_content_disposition(disposition: str, filename: str | None = None) -> str:
    """Build an RFC 5987 Content-Disposition header matching ``S3Storage``."""
    if not isinstance(filename, str) or not filename:
        filename = uuid.uuid4().hex
    encoded = quote(filename)
    return f"{disposition}; filename*=UTF-8''{encoded}"


def sign_upload_token(object_name: str, file_type: str | None, file_size: int, expiration: int) -> str:
    normalized = normalize_object_name(object_name)
    payload = {
        "k": normalized,
        "ct": (file_type or "").strip(),
        "ms": int(file_size),
        "exp": int(time.time()) + int(expiration),
    }
    return signing.dumps(payload, salt=UPLOAD_SIGNING_SALT, compress=True)


def verify_upload_token(token: str) -> dict:
    if not token:
        raise signing.BadSignature("Missing upload token.")
    payload = signing.loads(token, salt=UPLOAD_SIGNING_SALT)
    if not isinstance(payload, dict) or "k" not in payload or "exp" not in payload or "ms" not in payload:
        raise signing.BadSignature("Malformed upload token.")
    if time.time() > float(payload["exp"]):
        raise signing.SignatureExpired("Upload token expired.")
    normalize_object_name(payload["k"])
    return payload


def sign_download_token(
    object_name: str,
    disposition: str,
    filename: str | None,
    content_type: str,
    expiration: int,
) -> str:
    normalized = normalize_object_name(object_name)
    payload = {
        "k": normalized,
        "d": disposition,
        "fn": truncate_token_filename(filename),
        "ct": content_type,
        "exp": int(time.time()) + int(expiration),
    }
    return signing.dumps(payload, salt=DOWNLOAD_SIGNING_SALT, compress=True)


def verify_download_token(token: str) -> dict:
    if not token:
        raise signing.BadSignature("Missing download token.")
    payload = signing.loads(token, salt=DOWNLOAD_SIGNING_SALT)
    if not isinstance(payload, dict) or "k" not in payload or "exp" not in payload:
        raise signing.BadSignature("Malformed download token.")
    if time.time() > float(payload["exp"]):
        raise signing.SignatureExpired("Download token expired.")
    normalize_object_name(payload["k"])
    return payload


def write_chunks_atomically(target_path: str, chunks, max_size: int | None = None) -> int:
    """Write byte *chunks* to a temporary file in *target_path*'s directory, then replace atomically."""
    parent_dir = os.path.dirname(target_path)
    os.makedirs(parent_dir, exist_ok=True)
    tmp_path = None
    total_written = 0
    try:
        with tempfile.NamedTemporaryFile(dir=parent_dir, prefix=".dflow-upload-", delete=False) as tmp_file:
            tmp_path = tmp_file.name
            for chunk in chunks:
                if not chunk:
                    continue
                total_written += len(chunk)
                if max_size is not None and total_written > max_size:
                    raise ValueError("Uploaded file exceeds maximum allowed size.")
                tmp_file.write(chunk)
        os.chmod(tmp_path, 0o640)
        os.replace(tmp_path, target_path)
        tmp_path = None
        return total_written
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def _resolve_public_base_url(request=None) -> str:
    """Resolve the public origin for signed local-fs upload/download URLs."""
    configured_url = (
        os.environ.get("WEB_URL")
        or os.environ.get("APP_URL")
        or getattr(settings, "WEB_URL", None)
        or ""
    ).strip()

    if request is not None:
        if configured_url.lower().startswith("https://") or request.is_secure():
            scheme = "https"
        else:
            scheme = getattr(request, "scheme", "http") or "http"
        return f"{scheme}://{request.get_host()}"

    if configured_url:
        parsed = urlparse(configured_url)
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}"
        return configured_url.rstrip("/")

    return ""


def _compute_file_etag(file_path: str) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with open(file_path, "rb") as handle:
        while True:
            chunk = handle.read(_COPY_CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return f'"{digest.hexdigest()}"'


class LocalFSStorage(FileSystemStorage):
    """Local filesystem storage matching ``S3Storage``'s public interface."""

    def __init__(self, request=None, location=None, base_url=None, **kwargs):
        self.request = request
        self.signed_url_expiration = int(os.environ.get("SIGNED_URL_EXPIRATION", "3600"))
        resolved_location = os.path.abspath(location) if location else get_local_storage_root()
        super().__init__(location=resolved_location, base_url=base_url, **kwargs)

    def url(self, name, parameters=None, expire=None, http_method=None):
        return name

    def _target_path(self, object_name) -> str:
        return resolve_storage_path(self.location, object_name)

    def generate_presigned_post(self, object_name, file_type, file_size, expiration=None):
        """Return a presigned multipart POST payload compatible with S3 presigned POST clients."""
        if expiration is None:
            expiration = self.signed_url_expiration
        try:
            normalized = normalize_object_name(object_name)
            token = sign_upload_token(
                object_name=normalized,
                file_type=file_type,
                file_size=int(file_size),
                expiration=int(expiration),
            )
            base_url = _resolve_public_base_url(self.request)
            return {
                "url": f"{base_url}{UPLOAD_ENDPOINT_PATH}",
                "fields": {
                    "key": normalized,
                    "Content-Type": file_type or "application/octet-stream",
                    "token": token,
                },
            }
        except Exception as exc:
            log_exception(exc)
            return None

    def generate_presigned_url(
        self,
        object_name,
        expiration=None,
        http_method="GET",
        disposition="inline",
        filename=None,
        content_type=None,
    ):
        """Return a signed download URL enforcing ``INLINE_SAFE_MIME_TYPES``."""
        if expiration is None:
            expiration = self.signed_url_expiration
        try:
            normalized = normalize_object_name(object_name)
            parsed_type = content_type.split(";")[0].strip().lower() if isinstance(content_type, str) else ""
            if disposition == "inline" and parsed_type in settings.INLINE_SAFE_MIME_TYPES:
                pinned_disposition = "inline"
                pinned_type = parsed_type
            else:
                pinned_disposition = "attachment"
                pinned_type = (
                    parsed_type
                    or mimetypes.guess_type(filename or normalized)[0]
                    or "application/octet-stream"
                )

            token = sign_download_token(
                object_name=normalized,
                disposition=pinned_disposition,
                filename=filename,
                content_type=pinned_type,
                expiration=int(expiration),
            )
            base_url = _resolve_public_base_url(self.request)
            query = urlencode({"token": token})
            return f"{base_url}{DOWNLOAD_ENDPOINT_PATH}?{query}"
        except Exception as exc:
            log_exception(exc)
            return None

    def get_object_metadata(self, object_name):
        """Return S3-shaped metadata for *object_name*, or ``None`` if missing."""
        try:
            target = self._target_path(object_name)
            if not os.path.isfile(target):
                return None
            stat_result = os.stat(target)
            guessed_type = mimetypes.guess_type(target)[0] or "application/octet-stream"
            return {
                "ContentType": guessed_type,
                "ContentLength": stat_result.st_size,
                "LastModified": datetime.fromtimestamp(stat_result.st_mtime, tz=timezone.utc).isoformat(),
                "ETag": _compute_file_etag(target),
                "Metadata": {},
            }
        except Exception as exc:
            log_exception(exc)
            return None

    def copy_object(self, object_name, new_object_name):
        """Copy an object on local disk atomically."""
        try:
            source = self._target_path(object_name)
            destination = self._target_path(new_object_name)
            if not os.path.isfile(source):
                return None

            parent_dir = os.path.dirname(destination)
            os.makedirs(parent_dir, exist_ok=True)
            tmp_path = None
            try:
                with tempfile.NamedTemporaryFile(dir=parent_dir, prefix=".dflow-copy-", delete=False) as tmp_file:
                    tmp_path = tmp_file.name
                    with open(source, "rb") as src_handle:
                        shutil.copyfileobj(src_handle, tmp_file, length=_COPY_CHUNK_SIZE)
                os.chmod(tmp_path, 0o640)
                os.replace(tmp_path, destination)
                tmp_path = None
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass

            stat_result = os.stat(destination)
            return {
                "CopyObjectResult": {
                    "LastModified": datetime.fromtimestamp(stat_result.st_mtime, tz=timezone.utc).isoformat(),
                    "ETag": _compute_file_etag(destination),
                }
            }
        except Exception as exc:
            log_exception(exc)
            return None

    def upload_file(
        self,
        file_obj,
        object_name: str,
        content_type: str | None = None,
        extra_args: dict | None = None,
    ) -> bool:
        """Write a file-like object directly to local storage."""
        try:
            target = self._target_path(object_name)

            def _iter_chunks():
                while True:
                    data = file_obj.read(_COPY_CHUNK_SIZE)
                    if not data:
                        break
                    yield data

            write_chunks_atomically(target, _iter_chunks())
            return True
        except Exception as exc:
            log_exception(exc)
            return False

    def delete_files(self, object_names) -> bool:
        """Delete one or more objects from local storage (missing files are ignored)."""
        try:
            for object_name in object_names:
                if not object_name:
                    continue
                target = self._target_path(object_name)
                try:
                    os.unlink(target)
                except FileNotFoundError:
                    continue
            return True
        except Exception as exc:
            log_exception(exc)
            return False
