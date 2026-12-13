# ChineseThings

This repository contains the WordPress theme and container bootstrap source for the ChineseThings smart-home storefront.

The public-source CI workflow builds the image locally for AMD64 and ARM64 and runs synthetic WordPress/MariaDB smoke checks. Pull-request CI is read-only and does not publish an image or deploy to a server.

## Local smoke test

```sh
docker buildx build --platform linux/amd64 --load --tag chinesethings-ci:smoke .
bash scripts/ci/smoke.sh amd64
```

## Manual ARM64 release

`.github/workflows/release-arm64.yml` is manually dispatched by the repository owner from `main` only. The `publish` input defaults to `false`; every dispatch checks package metadata and makes a hosted, non-publishing ARM64 build for audit. The audit scans image configuration and every layer for secrets, WordPress user data, repository/operations files, and inappropriate theme assets; it emits only redacted rule/layer identifiers, never values or paths, and uploads no scan report. It allows only the known non-secret Debian-generated `ssl-cert-snakeoil.key` and standard WordPress sample material in the base image. If publication is explicitly approved, only the successfully audited image archive is transferred to the publish job, where its checksum and image ID are rechecked before the immutable full-source-SHA tag is pushed. The workflow has no deployment or Oracle steps; consumers should use `ghcr.io/ewan-wang/chinesethings-public@sha256:…`, not the tag.

The existing GHCR package is intentionally public. Before setting `publish=true`, an owner must confirm that the exact package `ewan-wang/chinesethings-public` is public, linked to this repository, and has the intended repository access settings. The workflow fails closed unless the GitHub API reports the exact owner, package name/type, public visibility, and repository association, and a separate confirmation input records the human review because the API does not expose all access/inheritance settings. It also refuses to reuse an existing full-SHA ARM64 tag. Pull-request CI performs non-publishing image builds and audits only; it does not publish the package or deploy to a server.

GitHub-native SLSA provenance is generated for the exact ARM64 digest using `actions/attest` and attached to GHCR. It uses GitHub's short-lived OIDC/Sigstore flow, not a KMS key. Because this repository is public, provenance includes public workflow/source identity metadata.
