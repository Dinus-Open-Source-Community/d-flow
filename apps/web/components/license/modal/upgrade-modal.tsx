/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import { observer } from "mobx-react";
import { Button } from "@makeplane/propel/components/button";
import {
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogMain,
  DialogTitle,
} from "@makeplane/propel/components/dialog";
import { Icon } from "@makeplane/propel/components/icon";
import { Github, PagesOutline } from "@makeplane/propel/icons";
import packageJson from "package.json";

const DFLOW_REPO_URL = "https://github.com/Dinus-Open-Source-Community/d-flow";
const DFLOW_LICENSE_URL = "https://github.com/Dinus-Open-Source-Community/d-flow/blob/preview/LICENSE.txt";
const DFLOW_FORK_GUIDE_URL = "https://github.com/Dinus-Open-Source-Community/d-flow/blob/preview/FORK.md";

export type PaidPlanUpgradeModalProps = {
  isOpen: boolean;
  handleClose: () => void;
};

export const PaidPlanUpgradeModal = observer(function PaidPlanUpgradeModal(props: PaidPlanUpgradeModalProps) {
  const { isOpen, handleClose } = props;

  return (
    <Dialog
      open={isOpen}
      onOpenChange={(open) => {
        if (!open) handleClose();
      }}
    >
      <DialogContent size="lg" aria-labelledby="dflow-legal-notices-title">
        <DialogMain>
          <DialogTitle id="dflow-legal-notices-title">DFlow — Open-Source Edition (v{packageJson.version})</DialogTitle>
          <DialogBody tabIndex={0}>
            <div className="space-y-4 text-body-sm-regular text-secondary">
              <p className="text-primary">
                Every capability in this DFlow build is open-source and included with no paid tiers.
              </p>

              <div className="space-y-2 rounded-md border border-subtle bg-layer-1 p-3.5 text-body-xs-regular">
                <h3 className="text-body-xs-semibold text-primary">
                  License &amp; Appropriate Legal Notices (AGPL-3.0-only)
                </h3>
                <p>
                  Original work &copy; 2023&ndash;present Plane Software, Inc. and contributors. Modifications &copy;
                  2026&ndash;present Doscom (Dinus Open Source Community) and contributors.
                </p>
                <p>
                  This program is free software licensed under the GNU Affero General Public License v3.0
                  (AGPL-3.0-only). Licensees may copy, modify, and convey this work under the terms of AGPL-3.0. This
                  program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the
                  implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
                </p>
                <p>
                  Under Section 13 of AGPL-3.0, the complete corresponding source code of this modified version is
                  publicly available at{" "}
                  <a
                    href={DFLOW_REPO_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="font-medium text-accent-primary hover:underline"
                  >
                    github.com/Dinus-Open-Source-Community/d-flow
                  </a>
                  .
                </p>
              </div>

              <div className="space-y-1 text-body-xs-regular text-tertiary">
                <p>
                  DFlow is an independent, community-driven fork of{" "}
                  <a
                    href="https://github.com/makeplane/plane"
                    target="_blank"
                    rel="noopener noreferrer"
                    className="underline hover:text-primary"
                  >
                    Plane
                  </a>{" "}
                  maintained by Doscom (Dinus Open Source Community). It is not affiliated with, endorsed by, or
                  officially supported by Plane Software, Inc. &ldquo;Plane&rdquo; and the Plane logo are trademarks of
                  Plane Software, Inc.
                </p>
                <p>
                  See{" "}
                  <a
                    href={DFLOW_FORK_GUIDE_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="underline hover:text-primary"
                  >
                    FORK.md
                  </a>{" "}
                  for upstream attribution and fork maintenance details.
                </p>
              </div>
            </div>
          </DialogBody>
          <DialogActions>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                stretch="auto"
                nativeButton={false}
                render={<a href={DFLOW_REPO_URL} target="_blank" rel="noopener noreferrer" aria-label="Source Code" />}
                icon={<Icon icon={Github} />}
                label="Source Code"
              />
              <Button
                variant="secondary"
                size="sm"
                stretch="auto"
                nativeButton={false}
                render={
                  <a
                    href={DFLOW_LICENSE_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label="View AGPL-3.0 License"
                  />
                }
                icon={<Icon icon={PagesOutline} />}
                label="View AGPL-3.0 License"
              />
            </div>
            <Button variant="primary" size="sm" stretch="auto" label="Close" onClick={handleClose} />
          </DialogActions>
        </DialogMain>
      </DialogContent>
    </Dialog>
  );
});
