# Copyright (c) 2026-present Doscom (Dinus Open Source Community) and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for the DFlow local filesystem storage backend (STORAGE_MODE=local-fs)."""

from datetime import timedelta
import io
import os
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

from django.core.exceptions import SuspiciousFileOperation
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
import pytest

from plane.bgtasks.export_task import upload_to_s3
from plane.bgtasks.exporter_expired_task import delete_old_s3_link
from plane.db.models import ExporterHistory
from plane.ext.local_storage.storage import (
    DOWNLOAD_ENDPOINT_PATH,
    UPLOAD_ENDPOINT_PATH,
    LocalFSStorage,
    normalize_object_name,
    resolve_storage_path,
)
from plane.settings.storage import S3Storage

pytestmark = pytest.mark.unit


@pytest.fixture
def local_fs_env(tmp_path, monkeypatch, settings):
    root = tmp_path / "uploads"
    root.mkdir()
    monkeypatch.setenv("STORAGE_MODE", "local-fs")
    monkeypatch.setenv("LOCAL_STORAGE_ROOT", str(root))
    monkeypatch.setenv("WEB_URL", "https://dflow.example.com")
    settings.USE_LOCAL_FS_STORAGE = True
    settings.USE_MINIO = False
    settings.LOCAL_STORAGE_ROOT = str(root)
    settings.WEB_URL = "https://dflow.example.com"
    return root


class TestS3StorageDispatch:
    def test_s3_storage_returns_local_fs_without_boto3(self, local_fs_env):
        with patch("plane.settings.storage.boto3") as mock_boto3:
            storage = S3Storage()

        assert isinstance(storage, LocalFSStorage)
        assert storage.location == str(local_fs_env)
        mock_boto3.client.assert_not_called()

    def test_create_bucket_creates_local_root_without_boto3(self, tmp_path, monkeypatch):
        target = tmp_path / "new-uploads-dir"
        monkeypatch.setenv("STORAGE_MODE", "local-fs")
        monkeypatch.setenv("LOCAL_STORAGE_ROOT", str(target))

        out = io.StringIO()
        with patch("plane.db.management.commands.create_bucket.boto3") as mock_boto3:
            call_command("create_bucket", stdout=out)

        assert target.is_dir()
        assert "Local filesystem storage enabled" in out.getvalue()
        mock_boto3.client.assert_not_called()


class TestLocalFSPathSecurity:
    @pytest.mark.parametrize(
        "bad_key",
        [
            "",
            "   ",
            "/",
            "../secret.txt",
            "ws/../../etc/passwd",
            "ws/./file.png",
            "ws//file.png",
            "ws\\file.png",
            "ws/bad\x00name.png",
        ],
    )
    def test_rejects_unsafe_object_names(self, bad_key):
        with pytest.raises(SuspiciousFileOperation):
            normalize_object_name(bad_key)

    def test_rejects_symlink_escape(self, tmp_path):
        root = tmp_path / "root"
        outside = tmp_path / "outside"
        root.mkdir()
        outside.mkdir()
        link_dir = root / "ws"
        os.symlink(outside, link_dir)

        with pytest.raises(SuspiciousFileOperation):
            resolve_storage_path(str(root), "ws/escape.txt")


class TestLocalFSStorageOperations:
    def test_upload_metadata_copy_delete_lifecycle(self, local_fs_env):
        storage = LocalFSStorage()
        payload = b"hello dflow local-fs"

        assert storage.upload_file(io.BytesIO(payload), "ws-1/avatar.png", content_type="image/png") is True
        assert (local_fs_env / "ws-1" / "avatar.png").read_bytes() == payload

        meta = storage.get_object_metadata("ws-1/avatar.png")
        assert meta is not None
        assert meta["ContentLength"] == len(payload)
        assert meta["ContentType"] == "image/png"
        assert meta["ETag"].startswith('"') and meta["ETag"].endswith('"')
        assert storage.get_object_metadata("ws-1/missing.png") is None

        copy_res = storage.copy_object("ws-1/avatar.png", "ws-1/avatar-copy.png")
        assert copy_res is not None
        assert (local_fs_env / "ws-1" / "avatar-copy.png").read_bytes() == payload
        assert storage.copy_object("ws-1/missing.png", "ws-1/out.png") is None

        assert storage.delete_files(["ws-1/avatar.png", "ws-1/does-not-exist.png"]) is True
        assert not (local_fs_env / "ws-1" / "avatar.png").exists()
        assert (local_fs_env / "ws-1" / "avatar-copy.png").exists()


class TestLocalFSSignedEndpoints:
    def test_presigned_upload_and_inline_image_download_roundtrip(self, local_fs_env):
        req = Mock()
        req.scheme = "http"
        req.is_secure.return_value = False
        req.get_host.return_value = "dflow.example.com"

        storage = LocalFSStorage(request=req)
        presigned = storage.generate_presigned_post("ws-1/photo.png", "image/png", 1024)
        assert presigned is not None
        assert presigned["url"] == f"https://dflow.example.com{UPLOAD_ENDPOINT_PATH}"

        client = Client()
        file_bytes = b"\x89PNG\r\n\x1a\nfake-png-content"
        upload_resp = client.post(
            UPLOAD_ENDPOINT_PATH,
            {
                **presigned["fields"],
                "file": SimpleUploadedFile("photo.png", file_bytes, content_type="image/png"),
            },
        )
        assert upload_resp.status_code == 204
        assert (local_fs_env / "ws-1" / "photo.png").read_bytes() == file_bytes

        download_url = storage.generate_presigned_url(
            "ws-1/photo.png",
            disposition="inline",
            filename="my photo.png",
            content_type="image/png",
        )
        parsed = urlparse(download_url)
        assert parsed.path == DOWNLOAD_ENDPOINT_PATH

        resp = client.get(f"{parsed.path}?{parsed.query}")
        assert resp.status_code == 200
        assert b"".join(resp.streaming_content) == file_bytes
        assert resp["Content-Type"] == "image/png"
        assert resp["Content-Disposition"] == "inline; filename*=UTF-8''my%20photo.png"
        assert resp["X-Content-Type-Options"] == "nosniff"
        assert "private" in resp["Cache-Control"]

        head_resp = client.head(f"{parsed.path}?{parsed.query}")
        assert head_resp.status_code == 200
        assert head_resp["Content-Type"] == "image/png"

    @pytest.mark.parametrize("unsafe_mime", ["image/svg+xml", "text/html", "application/pdf", ""])
    def test_non_allowlisted_mime_is_forced_to_attachment(self, local_fs_env, unsafe_mime):
        storage = LocalFSStorage()
        storage.upload_file(io.BytesIO(b"<svg/>"), "ws-1/file.svg")

        download_url = storage.generate_presigned_url(
            "ws-1/file.svg",
            disposition="inline",
            filename="vector.svg",
            content_type=unsafe_mime,
        )
        parsed = urlparse(download_url)
        resp = Client().get(f"{parsed.path}?{parsed.query}")

        assert resp.status_code == 200
        assert resp["Content-Disposition"].startswith("attachment;")
        assert resp["X-Content-Type-Options"] == "nosniff"
        assert resp["Cache-Control"] == "private, no-store"

    def test_rejects_expired_tampered_cross_salt_and_oversized_requests(self, local_fs_env):
        storage = LocalFSStorage()
        client = Client()

        # Expired upload token
        expired_post = storage.generate_presigned_post("ws-1/old.png", "image/png", 1024, expiration=-10)
        resp = client.post(
            UPLOAD_ENDPOINT_PATH,
            {
                **expired_post["fields"],
                "file": SimpleUploadedFile("old.png", b"data", content_type="image/png"),
            },
        )
        assert resp.status_code == 403

        # Tampered token
        valid_post = storage.generate_presigned_post("ws-1/test.png", "image/png", 16)
        tampered_fields = dict(valid_post["fields"], token=valid_post["fields"]["token"] + "x")
        resp = client.post(
            UPLOAD_ENDPOINT_PATH,
            {
                **tampered_fields,
                "file": SimpleUploadedFile("test.png", b"1234", content_type="image/png"),
            },
        )
        assert resp.status_code == 403

        # Cross-salt token reuse (upload token passed to download endpoint)
        resp = client.get(f"{DOWNLOAD_ENDPOINT_PATH}?token={valid_post['fields']['token']}")
        assert resp.status_code == 403

        # Key mismatch
        mismatch_fields = dict(valid_post["fields"], key="ws-1/other.png")
        resp = client.post(
            UPLOAD_ENDPOINT_PATH,
            {
                **mismatch_fields,
                "file": SimpleUploadedFile("test.png", b"1234", content_type="image/png"),
            },
        )
        assert resp.status_code == 403

        # Oversized upload (> 16 bytes)
        resp = client.post(
            UPLOAD_ENDPOINT_PATH,
            {
                **valid_post["fields"],
                "file": SimpleUploadedFile("test.png", b"x" * 64, content_type="image/png"),
            },
        )
        assert resp.status_code == 413
        assert not (local_fs_env / "ws-1" / "test.png").exists()

    def test_upload_at_exact_file_size_limit_passes_middleware(self, local_fs_env, settings):
        settings.FILE_SIZE_LIMIT = 1024
        settings.DATA_UPLOAD_MAX_MEMORY_SIZE = 1024

        storage = LocalFSStorage()
        presigned = storage.generate_presigned_post("ws-1/exact.bin", "application/octet-stream", 1024)
        payload = b"a" * 1024

        resp = Client().post(
            UPLOAD_ENDPOINT_PATH,
            {
                **presigned["fields"],
                "file": SimpleUploadedFile("exact.bin", payload, content_type="application/octet-stream"),
            },
        )
        assert resp.status_code == 204
        assert (local_fs_env / "ws-1" / "exact.bin").read_bytes() == payload

    def test_endpoints_return_404_when_local_fs_disabled(self, monkeypatch, settings):
        monkeypatch.setenv("STORAGE_MODE", "s3")
        settings.USE_LOCAL_FS_STORAGE = False
        client = Client()

        assert client.post(UPLOAD_ENDPOINT_PATH, {}).status_code == 404
        assert client.get(f"{DOWNLOAD_ENDPOINT_PATH}?token=abc").status_code == 404


@pytest.mark.django_db
class TestLocalFSExportTasks:
    def test_export_upload_and_expired_cleanup(self, local_fs_env, workspace, create_user):
        exporter = ExporterHistory.objects.create(workspace=workspace, initiated_by=create_user, provider="json")
        zip_bytes = b"PK\x03\x04fake-export-zip"

        with patch("plane.bgtasks.export_task.boto3") as mock_boto3:
            upload_to_s3(io.BytesIO(zip_bytes), workspace.id, exporter.token, workspace.slug)

        mock_boto3.client.assert_not_called()
        exporter.refresh_from_db()
        assert exporter.status == "completed"
        assert exporter.token in exporter.key
        assert exporter.url is not None
        assert len(exporter.url) <= 800
        assert (local_fs_env / exporter.key).read_bytes() == zip_bytes

        # Download via generated signed URL
        parsed = urlparse(exporter.url)
        token = parse_qs(parsed.query)["token"][0]
        resp = Client().get(f"{DOWNLOAD_ENDPOINT_PATH}?token={token}")
        assert resp.status_code == 200
        assert b"".join(resp.streaming_content) == zip_bytes
        assert resp["Content-Disposition"].startswith("attachment;")

        # Expire and clean up
        ExporterHistory.objects.filter(pk=exporter.pk).update(created_at=timezone.now() - timedelta(days=9))
        with patch("plane.bgtasks.exporter_expired_task.boto3") as mock_exp_boto3:
            delete_old_s3_link()

        mock_exp_boto3.client.assert_not_called()
        exporter.refresh_from_db()
        assert exporter.url is None
        assert not (local_fs_env / exporter.key).exists()
