# Security policy

DFlow is an independent fork of [Plane](https://github.com/makeplane/plane) maintained
by Doscom (Dinus Open Source Community). DFlow vulnerabilities should not be sent to
Plane's security contact unless the issue has also been confirmed in upstream Plane.

## Reporting a vulnerability

Report security vulnerabilities privately through
[GitHub Private Vulnerability Reporting](https://github.com/Dinus-Open-Source-Community/d-flow/security/advisories/new).
Do not open a public issue or pull request for security vulnerabilities.

Include the affected branch or commit, impact, minimal reproduction steps, and any
proposed mitigation. Remove unrelated secrets and personal data from your report.

If the vulnerability also reproduces on an unmodified upstream Plane build, report it
separately according to
[Plane's security policy](https://github.com/makeplane/plane/blob/preview/SECURITY.md).

Please keep findings confidential until a fix is available. Do not access or alter data
beyond what is necessary for a proof of concept, and do not run disruptive tests,
automated vulnerability scans against systems you do not own, social engineering, spam,
or denial-of-service attacks.

## Scope

In scope is code maintained in this repository, including DFlow-specific features,
configuration, and customizations.

Reports about upstream dependencies must demonstrate a concrete impact on DFlow.
Findings that require physical access, a man-in-the-middle position, or attacks against
unrelated third-party deployments are out of scope.
