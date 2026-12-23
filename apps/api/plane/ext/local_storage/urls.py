# Copyright (c) 2026-present Doscom (Dinus Open Source Community) and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

from django.urls import path

from .views import local_storage_download, local_storage_upload

urlpatterns = [
    path("upload/", local_storage_upload, name="local-storage-upload"),
    path("download/", local_storage_download, name="local-storage-download"),
]
