# devsecops-pipeline

A GitHub Actions pipeline that treats security checks as part of the build: static analysis, secret scanning, dependency auditing, container scanning, an SBOM, and signed images with build provenance. The workload is a small link-shortener API in Flask, so every stage has something real to check.

[![Secure pipeline](https://github.com/umair935/devsecops-pipeline/actions/workflows/pipeline.yml/badge.svg)](https://github.com/umair935/devsecops-pipeline/actions/workflows/pipeline.yml)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?style=flat&logo=githubactions&logoColor=white)
![Trivy](https://img.shields.io/badge/Trivy-1904DA?style=flat&logo=aquasecurity&logoColor=white)
![Sigstore](https://img.shields.io/badge/signed%20with-Sigstore-2E3B4E?style=flat)
![Python](https://img.shields.io/badge/Python-3.15-3776AB?style=flat&logo=python&logoColor=white)

<p align="center"><img src="docs/images/poster.jpg" alt="devsecops-pipeline overview" width="460"></p>

## Screenshots

<p>
  <img src="docs/images/01-four-checks-then-the-build.jpg" alt="Four checks, then the build" width="49%">
  <img src="docs/images/02-what-stops-the-build.jpg" alt="What stops the build" width="49%">
  <img src="docs/images/03-signed-without-storing-any-keys.jpg" alt="Signed without storing any keys" width="49%">
  <img src="docs/images/04-the-published-image.jpg" alt="The published image" width="49%">
  <img src="docs/images/05-kept-up-to-date-on-its-own.jpg" alt="Kept up to date on its own" width="49%">
</p>

## Pipeline

```mermaid
flowchart LR
  subgraph checks [Run in parallel]
    t[Lint + tests<br/>ruff, pytest, 85% coverage]
    s[SAST<br/>CodeQL, Bandit]
    g[Secrets<br/>gitleaks]
    d[Dependencies<br/>pip-audit]
  end
  checks --> c[Dockerfile scan<br/>Trivy config]
  c --> b[Build image]
  b --> v[Image scan<br/>Trivy, SARIF to Security tab]
  v --> st[Smoke test]
  st --> sb[SBOM<br/>Syft, SPDX]
  sb -->|main only| p[Push to GHCR]
  p --> sign[cosign keyless sign<br/>+ SBOM attestation]
  sign --> prov[Build provenance]
  prov --> ver[Verify signature]
```

| Stage | Tool | Fails the build when |
|---|---|---|
| Lint and tests | ruff (with the flake8-bandit rules), pytest | any lint error, failing test, or coverage under 85% |
| Static analysis | CodeQL `security-extended`, Bandit | Bandit finds a medium or high issue; CodeQL results go to the Security tab |
| Secrets | gitleaks over the whole history | a secret is found in any commit |
| Dependencies | pip-audit | a pinned package has a known vulnerability |
| Dockerfile | Trivy config scan | a critical or high misconfiguration |
| Image | Trivy image scan | a critical or high vulnerability that has a fix available |
| Supply chain | Syft, cosign, GitHub attestations | signing or verification fails |

Pull requests run everything up to the SBOM. Pushes to `main` also publish, sign and attest the image. A weekly scheduled run rescans for newly published CVEs, and Dependabot keeps packages, the base image and actions up to date. Keyless signing uses the workflow's OIDC identity, so there are no signing keys to store or rotate.

## The service

| Method | Path | Auth | |
|---|---|---|---|
| `POST` | `/links` | `X-API-Key` | Create a short link: `{"url": "https://...", "code": "optional"}` |
| `GET` | `/links/{code}` | `X-API-Key` | Target URL and click count |
| `GET` | `/{code}` | none | Redirect |
| `GET` | `/health` | none | Health check |

Hardening in the app itself:

- Only absolute `http`/`https` URLs with a host are accepted; `javascript:`, `data:`, embedded credentials, whitespace and CR/LF (header injection) are rejected
- The API key is compared in constant time, and the app refuses to start without one
- Strict security headers on every response, including a deny-all Content-Security-Policy
- Request bodies are capped at 16 KB
- The container runs as a non-root user and applies OS security updates at build time

## Run it

```bash
docker build -t links .
docker run -p 8000:8000 -e API_KEY=$(openssl rand -hex 16) -v links-data:/data links
```

## Verify a published image

```bash
cosign verify ghcr.io/umair935/devsecops-pipeline:main \
  --certificate-identity-regexp '^https://github.com/umair935/devsecops-pipeline/' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

See [SECURITY.md](SECURITY.md) for the reporting policy and attestation checks.

## Development

```bash
pip install -r requirements-dev.txt
pytest
ruff check .
bandit -c pyproject.toml -r app
pip-audit -r requirements.txt
```

## License

MIT
