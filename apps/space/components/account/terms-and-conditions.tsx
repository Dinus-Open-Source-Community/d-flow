/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

type Props = {
  isSignUp?: boolean;
};

const LEGAL_LINKS = {
  license: "https://github.com/Dinus-Open-Source-Community/d-flow/blob/preview/LICENSE.txt",
  sourceCode: "https://github.com/Dinus-Open-Source-Community/d-flow",
} as const;

export function TermsAndConditions(props: Props) {
  const { isSignUp = false } = props;
  return (
    <span className="flex items-center justify-center py-6">
      <p className="text-center text-body-xs-regular whitespace-pre-line text-secondary">
        {isSignUp
          ? "By creating an account, you are accessing a self-hosted DFlow instance (Doscom)."
          : "By signing in, you are accessing a self-hosted DFlow instance (Doscom)."}
        {"\nLicensed under "}
        <a href={LEGAL_LINKS.license} target="_blank" rel="noopener noreferrer">
          <span className="text-body-xs-medium underline hover:cursor-pointer">AGPL-3.0-only</span>
        </a>
        {" · "}
        <a href={LEGAL_LINKS.sourceCode} target="_blank" rel="noopener noreferrer">
          <span className="text-body-xs-medium underline hover:cursor-pointer">Source Code</span>
        </a>
        {"."}
      </p>
    </span>
  );
}
