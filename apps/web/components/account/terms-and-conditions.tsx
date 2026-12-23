/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

import React from "react";
import { EAuthModes } from "@plane/constants";

interface TermsAndConditionsProps {
  authType?: EAuthModes;
}

const LEGAL_LINKS = {
  license: "https://github.com/Dinus-Open-Source-Community/d-flow/blob/preview/LICENSE.txt",
  sourceCode: "https://github.com/Dinus-Open-Source-Community/d-flow",
} as const;

const MESSAGES = {
  [EAuthModes.SIGN_UP]: "By creating an account, you are accessing a self-hosted DFlow instance (Doscom).",
  [EAuthModes.SIGN_IN]: "By signing in, you are accessing a self-hosted DFlow instance (Doscom).",
} as const;

function LegalLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <a href={href} className="text-secondary" target="_blank" rel="noopener noreferrer">
      <span className="text-body-xs-medium underline hover:cursor-pointer">{children}</span>
    </a>
  );
}

export function TermsAndConditions({ authType = EAuthModes.SIGN_IN }: TermsAndConditionsProps) {
  return (
    <div className="flex items-center justify-center">
      <p className="text-center text-body-xs-regular whitespace-pre-line text-tertiary">
        {`${MESSAGES[authType]}\nLicensed under `}
        <LegalLink href={LEGAL_LINKS.license}>AGPL-3.0-only</LegalLink>
        {" · "}
        <LegalLink href={LEGAL_LINKS.sourceCode}>Source Code</LegalLink>
        {"."}
      </p>
    </div>
  );
}
