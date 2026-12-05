# Security policy

## Reporting a vulnerability

Please report security issues privately through GitHub's "Report a vulnerability" button on the Security tab of this repository, rather than in a public issue. I aim to reply within a week.

## What the pipeline checks

Every pull request and push to `main` runs:

- **CodeQL** (security-extended queries) and **Bandit** on the Python code
- **gitleaks** on the full Git history for committed secrets
- **pip-audit** against the pinned dependencies
- **Trivy** on the Dockerfile and on the built image; fixable critical or high vulnerabilities fail the build

A scheduled run every Monday repeats the scans so newly published CVEs are caught even when the code has not changed. Dependabot opens weekly pull requests for Python packages, the base image and GitHub Actions.

## Verifying an image

Images on `main` are signed with Sigstore keyless signing and carry an SPDX SBOM attestation and build provenance:

```bash
cosign verify ghcr.io/umair935/devsecops-pipeline:main \
  --certificate-identity-regexp '^https://github.com/umair935/devsecops-pipeline/' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com

gh attestation verify oci://ghcr.io/umair935/devsecops-pipeline:main --owner umair935
```
