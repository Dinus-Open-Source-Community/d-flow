/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

const DFLOW_REPO_URL = "https://github.com/Dinus-Open-Source-Community/d-flow";

type TPoweredBy = {
  disabled?: boolean;
};

export function PoweredBy(props: TPoweredBy) {
  // props
  const { disabled = false } = props;

  if (disabled) return null;

  return (
    <a
      href={DFLOW_REPO_URL}
      className="fixed right-5 bottom-2.5 !z-[999999] flex items-center gap-1 rounded-sm border border-subtle bg-layer-3 px-2 py-1 shadow-raised-100"
      target="_blank"
      rel="noreferrer noopener"
    >
      <div className="text-caption-sm-regular">
        Powered by <span className="font-semibold">DFlow</span> &middot; AGPL-3.0 Source
      </div>
    </a>
  );
}
