# ChineseThings

This repository contains the WordPress theme and container bootstrap source for the ChineseThings smart-home storefront.

The public-source CI workflow builds the image locally for AMD64 and ARM64 and runs synthetic WordPress/MariaDB smoke checks. Pull-request CI is read-only and does not publish an image or deploy to a server.

## Local smoke test

```sh
docker buildx build --platform linux/amd64 --load --tag chinesethings-ci:smoke .
bash scripts/ci/smoke.sh amd64
```

## Manual ARM64 release

`.github/workflows/release-arm64.yml` is manually dispatched by the repository owner from `main` only. Publishing is an explicit boolean input that defaults to `false`; the workflow has no deployment or Oracle steps. It builds only `linux/arm64`, publishes under the full source commit SHA, refuses to reuse an existing tag, and records the immutable digest. Consumers should use `ghcr.io/ewan-wang/chinesethings-public@sha256:…`, not the tag.

Before setting `publish=true`, an owner must verify the GHCR package is private and review its access/inheritance settings so a public repository or its forks do not gain unintended access. GitHub documents that a package linked to a repository inherits its access permissions by default (but not its visibility); see [package access and visibility](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility). The workflow checks the package's private visibility, repository association, and tag availability through the GitHub API; a separate confirmation input records the human review because GitHub's package API does not expose all access-inheritance settings. If the package is absent or unreadable to the repository-scoped token, preflight-only mode reports that state and publishing fails before the build or push. No package bootstrap or image push is performed by this repository's PR CI.

GitHub-native SLSA provenance is generated for the exact ARM64 digest using `actions/attest` and attached to GHCR. It uses GitHub's short-lived OIDC/Sigstore flow, not a KMS key. Because this repository is public, provenance includes public workflow/source identity metadata.
