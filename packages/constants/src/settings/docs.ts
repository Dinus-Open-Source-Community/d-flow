/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

const DFLOW_DOCS_URL = "https://github.com/Dinus-Open-Source-Community/d-flow#readme";

/** Help-center pages that settings headings link to with a "Docs" button. */
export const SETTINGS_DOCS_URLS = {
  // workspace
  exports: DFLOW_DOCS_URL,
  webhooks: DFLOW_DOCS_URL,
  // project
  states: DFLOW_DOCS_URL,
  labels: DFLOW_DOCS_URL,
  estimates: DFLOW_DOCS_URL,
  cycles: DFLOW_DOCS_URL,
  modules: DFLOW_DOCS_URL,
  views: DFLOW_DOCS_URL,
  pages: DFLOW_DOCS_URL,
  intake: DFLOW_DOCS_URL,
} as const;
