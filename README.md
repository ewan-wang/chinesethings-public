# ChineseThings

This repository contains the WordPress theme and container bootstrap source for the ChineseThings smart-home storefront.

The GitHub Actions workflow builds the image locally for AMD64 and ARM64 and runs synthetic WordPress/MariaDB smoke checks. It does not publish an image, use repository secrets, or deploy to a server.

## Local smoke test

```sh
docker buildx build --platform linux/amd64 --load --tag chinesethings-ci:smoke .
bash scripts/ci/smoke.sh amd64
```
