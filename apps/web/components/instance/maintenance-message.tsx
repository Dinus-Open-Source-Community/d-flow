/**
 * Copyright (c) 2023-present Plane Software, Inc. and contributors
 * SPDX-License-Identifier: AGPL-3.0-only
 * See the LICENSE file for details.
 */

export function MaintenanceMessage() {
  const linkMap = [
    {
      key: "issues",
      label: "DFlow Issues",
      value: "https://github.com/Dinus-Open-Source-Community/d-flow/issues",
    },
    {
      key: "source",
      label: "Source Code (AGPL-3.0)",
      value: "https://github.com/Dinus-Open-Source-Community/d-flow",
    },
  ];

  return (
    <>
      <div className="flex flex-col gap-2.5">
        <h1 className="text-left text-h5-semibold text-primary">
          &#x1F6A7; Looks like DFlow didn&apos;t start up correctly!
        </h1>
        <span className="text-left text-body-sm-medium text-secondary">
          Some services might have failed to start. Please check your container logs to identify and resolve the issue.
          If you&apos;re stuck, open an issue on the DFlow repository.
        </span>
      </div>
      <div className="mt-1 flex items-center justify-start gap-6">
        {linkMap.map((link) => (
          <div key={link.key}>
            <a
              href={link.value}
              target="_blank"
              rel="noopener noreferrer"
              className="text-body-xs-regular text-accent-primary hover:underline"
            >
              {link.label}
            </a>
          </div>
        ))}
      </div>
    </>
  );
}
