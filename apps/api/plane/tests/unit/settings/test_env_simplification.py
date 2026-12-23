# Copyright (c) 2026-present Doscom (Dinus Open Source Community) and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE.txt file for details.

"""Unit tests for simplified DFlow environment variable derivation."""

import importlib.util
from unittest.mock import Mock, patch

import pytest

from plane.settings import common
from plane.settings.storage import S3Storage


def _load_common_settings():
    """Execute a fresh copy of common.py against the current environment."""
    spec = importlib.util.spec_from_file_location("plane.settings._common_env_test", common.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.unit
class TestAppUrlDerivation:
    def test_app_url_populates_web_url_cors_cookies_and_s3_domain(self, monkeypatch):
        monkeypatch.delenv("WEB_URL", raising=False)
        monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
        monkeypatch.delenv("APP_BASE_URL", raising=False)
        monkeypatch.delenv("ADMIN_BASE_URL", raising=False)
        monkeypatch.delenv("SPACE_BASE_URL", raising=False)
        monkeypatch.delenv("LIVE_BASE_URL", raising=False)
        monkeypatch.setenv("APP_URL", "https://dflow.example.com")
        monkeypatch.setenv("STORAGE_MODE", "local")
        monkeypatch.delenv("USE_MINIO", raising=False)
        monkeypatch.setenv("AWS_S3_ENDPOINT_URL", "http://storage:9000")
        monkeypatch.setenv("AWS_S3_BUCKET_NAME", "uploads")

        settings = _load_common_settings()

        assert settings.WEB_URL == "https://dflow.example.com"
        assert settings.CORS_ALLOWED_ORIGINS == ["https://dflow.example.com"]
        assert settings.CORS_ALLOW_ALL_ORIGINS is False
        assert settings.SESSION_COOKIE_SECURE is True
        assert settings.CSRF_COOKIE_SECURE is True
        assert settings.USE_MINIO is True
        assert settings.AWS_S3_CUSTOM_DOMAIN == "dflow.example.com/uploads"
        assert settings.AWS_S3_URL_PROTOCOL == "https:"

    def test_explicit_web_url_takes_precedence_over_app_url(self, monkeypatch):
        monkeypatch.setenv("WEB_URL", "http://legacy.example.com")
        monkeypatch.setenv("APP_URL", "https://dflow.example.com")
        monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)
        monkeypatch.delenv("APP_BASE_URL", raising=False)

        settings = _load_common_settings()

        assert settings.WEB_URL == "http://legacy.example.com"
        assert settings.SESSION_COOKIE_SECURE is False


@pytest.mark.unit
class TestStorageModeAndMinioSSLInference:
    @pytest.mark.parametrize(
        "use_minio, storage_mode, expected_minio, expected_local_fs",
        [
            (None, "local", True, False),
            (None, "s3", False, False),
            (None, None, False, False),
            ("1", "s3", True, False),
            ("0", "local", False, False),
            (None, "local-fs", False, True),
            ("0", "local-fs", False, True),
            ("1", "local-fs", False, True),
        ],
    )
    def test_storage_mode_resolution(
        self, monkeypatch, use_minio, storage_mode, expected_minio, expected_local_fs
    ):
        if use_minio is None:
            monkeypatch.delenv("USE_MINIO", raising=False)
        else:
            monkeypatch.setenv("USE_MINIO", use_minio)

        if storage_mode is None:
            monkeypatch.delenv("STORAGE_MODE", raising=False)
        else:
            monkeypatch.setenv("STORAGE_MODE", storage_mode)

        settings = _load_common_settings()

        assert settings.USE_MINIO is expected_minio
        assert settings.USE_LOCAL_FS_STORAGE is expected_local_fs
        expected_backend = (
            "plane.ext.local_storage.storage.LocalFSStorage"
            if expected_local_fs
            else "plane.settings.storage.S3Storage"
        )
        assert settings.STORAGES["default"]["BACKEND"] == expected_backend

    @patch("plane.settings.storage.boto3")
    def test_minio_endpoint_infers_https_from_app_url_when_ssl_unset(self, mock_boto3, monkeypatch):
        mock_boto3.client.return_value = Mock()
        monkeypatch.delenv("USE_MINIO", raising=False)
        monkeypatch.setenv("STORAGE_MODE", "local")
        monkeypatch.delenv("MINIO_ENDPOINT_SSL", raising=False)
        monkeypatch.delenv("WEB_URL", raising=False)
        monkeypatch.setenv("APP_URL", "https://dflow.example.com")

        request = Mock()
        request.scheme = "http"
        request.get_host.return_value = "dflow.example.com"

        S3Storage(request=request)

        assert mock_boto3.client.call_args.kwargs["endpoint_url"] == "https://dflow.example.com"

    @patch("plane.settings.storage.boto3")
    def test_explicit_minio_endpoint_ssl_zero_overrides_https_app_url(self, mock_boto3, monkeypatch):
        mock_boto3.client.return_value = Mock()
        monkeypatch.setenv("USE_MINIO", "1")
        monkeypatch.setenv("MINIO_ENDPOINT_SSL", "0")
        monkeypatch.setenv("APP_URL", "https://dflow.example.com")

        request = Mock()
        request.scheme = "http"
        request.get_host.return_value = "dflow.example.com"

        S3Storage(request=request)

        assert mock_boto3.client.call_args.kwargs["endpoint_url"] == "http://dflow.example.com"
