/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React, { useState } from "react";
import { observer } from "mobx-react";
import { Github, HelpOutline, PagesOutline } from "@makeplane/propel/icons";
import { useTranslation } from "@plane/i18n";
// ui
import { Icon } from "@makeplane/propel/components/icon";
import { Menu, MenuContent, MenuFooter, MenuItem, MenuSeparator, MenuTrigger } from "@makeplane/propel/components/menu";
import { Tooltip } from "@makeplane/propel/components/tooltip";
import { IconButton } from "@makeplane/propel/elements/icon-button";
// components
import { ProductUpdatesModal } from "@/components/global";
import { PlaneVersionNumber } from "@/components/global/version-number";
// hooks
import { usePowerK } from "@/hooks/store/use-power-k";

const DFLOW_DOCS_URL = "https://github.com/Dinus-Open-Source-Community/d-flow#readme";
const DFLOW_REPO_URL = "https://github.com/Dinus-Open-Source-Community/d-flow";
const DFLOW_LICENSE_URL = "https://github.com/Dinus-Open-Source-Community/d-flow/blob/preview/LICENSE.txt";
const DFLOW_ISSUES_URL = "https://github.com/Dinus-Open-Source-Community/d-flow/issues";

export const HelpMenuRoot = observer(function HelpMenuRoot() {
  // store hooks
  const { t } = useTranslation();
  const { toggleShortcutsListModal } = usePowerK();
  // states
  const [isProductUpdatesModalOpen, setProductUpdatesModalOpen] = useState(false);

  return (
    <>
      <ProductUpdatesModal isOpen={isProductUpdatesModalOpen} handleClose={() => setProductUpdatesModalOpen(false)} />

      <Menu>
        <Tooltip label={t("power_k.group_titles.help")} side="bottom">
          <MenuTrigger
            render={
              <IconButton
                variant="ghost"
                size="md"
                aria-label={t("power_k.group_titles.help")}
                render={<button type="button" className="data-popup-open:bg-layer-transparent-active" />}
              >
                <HelpOutline className="size-4.5" />
              </IconButton>
            }
          />
        </Tooltip>
        <MenuContent
          side="bottom"
          align="end"
          footer={
            <MenuFooter>
              <PlaneVersionNumber />
            </MenuFooter>
          }
        >
          <MenuItem
            icon={<Icon icon={PagesOutline} tint="secondary" />}
            label={t("documentation")}
            onClick={() => window.open(DFLOW_DOCS_URL, "_blank", "noopener,noreferrer")}
          />
          <MenuItem
            icon={<Icon icon={Github} tint="secondary" />}
            label="Source Code (AGPL-3.0)"
            onClick={() => window.open(DFLOW_REPO_URL, "_blank", "noopener,noreferrer")}
          />
          <MenuItem
            icon={<Icon icon={PagesOutline} tint="secondary" />}
            label="License & Legal"
            onClick={() => window.open(DFLOW_LICENSE_URL, "_blank", "noopener,noreferrer")}
          />
          <MenuSeparator />
          <MenuItem label={t("keyboard_shortcuts")} onClick={() => toggleShortcutsListModal(true)} />
          <MenuItem label={t("whats_new")} onClick={() => setProductUpdatesModalOpen(true)} />
          <MenuItem
            label="Report an issue"
            onClick={() => window.open(DFLOW_ISSUES_URL, "_blank", "noopener,noreferrer")}
          />
        </MenuContent>
      </Menu>
    </>
  );
});
