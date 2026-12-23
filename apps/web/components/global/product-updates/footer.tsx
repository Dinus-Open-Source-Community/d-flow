/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { useTranslation } from "@plane/i18n";
// ui
import { Button } from "@makeplane/propel/components/button";
import { DialogActions, DialogInfo } from "@makeplane/propel/components/dialog";
import { Icon } from "@makeplane/propel/components/icon";
import { Github } from "@makeplane/propel/icons";

const DFLOW_REPO_URL = "https://github.com/Dinus-Open-Source-Community/d-flow";
const DFLOW_DOCS_URL = "https://github.com/Dinus-Open-Source-Community/d-flow#readme";
const DFLOW_RELEASES_URL = "https://github.com/Dinus-Open-Source-Community/d-flow/releases";
const DFLOW_ISSUES_URL = "https://github.com/Dinus-Open-Source-Community/d-flow/issues";
const DFLOW_LICENSE_URL = "https://github.com/Dinus-Open-Source-Community/d-flow/blob/preview/LICENSE.txt";

export function ProductUpdatesFooter() {
  const { t } = useTranslation();
  return (
    <DialogActions>
      <DialogInfo>
        <div className="flex items-center gap-2">
          <a
            href={DFLOW_DOCS_URL}
            target="_blank"
            className="text-body-xs-regular text-secondary underline-offset-1 outline-none hover:text-primary hover:underline"
            rel="noopener noreferrer"
          >
            {t("docs")}
          </a>
          <svg viewBox="0 0 2 2" className="h-0.5 w-0.5 fill-current">
            <circle cx={1} cy={1} r={1} />
          </svg>
          <a
            href={DFLOW_RELEASES_URL}
            target="_blank"
            className="text-body-xs-regular text-secondary underline-offset-1 outline-none hover:text-primary hover:underline"
            rel="noopener noreferrer"
          >
            {t("full_changelog")}
          </a>
          <svg viewBox="0 0 2 2" className="h-0.5 w-0.5 fill-current">
            <circle cx={1} cy={1} r={1} />
          </svg>
          <a
            href={DFLOW_ISSUES_URL}
            target="_blank"
            className="text-body-xs-regular text-secondary underline-offset-1 outline-none hover:text-primary hover:underline"
            rel="noopener noreferrer"
          >
            Issues
          </a>
          <svg viewBox="0 0 2 2" className="h-0.5 w-0.5 fill-current">
            <circle cx={1} cy={1} r={1} />
          </svg>
          <a
            href={DFLOW_LICENSE_URL}
            target="_blank"
            className="text-body-xs-regular text-secondary underline-offset-1 outline-none hover:text-primary hover:underline"
            rel="noopener noreferrer"
          >
            AGPL-3.0
          </a>
        </div>
      </DialogInfo>
      <Button
        variant="secondary"
        size="sm"
        stretch="auto"
        nativeButton={false}
        render={<a href={DFLOW_REPO_URL} target="_blank" rel="noopener noreferrer" aria-label="DFlow Source Code" />}
        icon={<Icon icon={Github} />}
        label="DFlow Source (AGPL-3.0)"
      />
    </DialogActions>
  );
}
