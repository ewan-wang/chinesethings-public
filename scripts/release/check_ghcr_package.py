#!/usr/bin/env python3
"""Fail-closed preflight for the manually triggered GHCR ARM64 release."""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Any

OWNER = "ewan-wang"
REPOSITORY = "ewan-wang/chinesethings-public"
PACKAGE = "chinesethings-public"
API_ROOT = "https://api.github.com"


def validate_package_state(
    package: dict[str, Any],
    versions: list[dict[str, Any]],
    source_sha: str,
    *,
    publish: bool,
    privacy_confirmed: bool,
) -> bool:
    """Validate package policy; return whether publication is authorized."""
    if not re.fullmatch(r"[0-9a-f]{40}", source_sha):
        raise ValueError("source commit must be a full lowercase Git SHA")
    if package.get("visibility") != "private":
        raise ValueError("GHCR package must have private visibility")
    repository = package.get("repository") or {}
    if repository.get("full_name", "").lower() != REPOSITORY:
        raise ValueError("GHCR package must be linked to the reviewed public repository")

    if not publish:
        return False
    if not privacy_confirmed:
        raise ValueError("confirm the package access/inheritance settings before publishing")

    tag = f"{source_sha}-arm64"
    existing_tags = {
        existing_tag
        for version in versions
        for existing_tag in (version.get("metadata", {}).get("container", {}).get("tags") or [])
    }
    if tag in existing_tags:
        raise ValueError("the full-SHA ARM64 tag already exists; refusing to overwrite it")
    return True


def _request_json(url: str, token: str) -> tuple[Any, str | None]:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "chinesethings-release-preflight",
        },
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response), response.headers.get("Link")


def _versions(token: str) -> list[dict[str, Any]]:
    url = f"{API_ROOT}/users/{OWNER}/packages/container/{PACKAGE}/versions?per_page=100"
    results: list[dict[str, Any]] = []
    while url:
        page, link_header = _request_json(url, token)
        if not isinstance(page, list):
            raise ValueError("unexpected GitHub package-versions response")
        results.extend(page)
        url = _next_url(link_header)
    return results


def _next_url(link_header: str | None) -> str:
    if not link_header:
        return ""
    for link in link_header.split(","):
        if 'rel="next"' not in link:
            continue
        match = re.search(r"<([^>]+)>", link)
        if match:
            return match.group(1)
    return ""


def _write_output(name: str, value: str) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if output_path:
        with open(output_path, "a", encoding="utf-8") as output:
            output.write(f"{name}={value}\n")


def _write_summary(message: str) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as summary:
            summary.write(f"{message}\n")


def main() -> int:
    token = os.environ.get("GH_TOKEN", "")
    if not token:
        print("GH_TOKEN is required; refusing publication", file=sys.stderr)
        return 1

    publish = os.environ.get("PUBLISH", "false").lower() == "true"
    privacy_confirmed = os.environ.get("CONFIRM_PRIVATE_PACKAGE_ACCESS", "false").lower() == "true"
    source_sha = os.environ.get("SOURCE_SHA", "")
    package_url = f"{API_ROOT}/users/{OWNER}/packages/container/{PACKAGE}"

    try:
        package, _ = _request_json(package_url, token)
    except urllib.error.HTTPError as error:
        if error.code == 404 and not publish:
            print("GHCR package was not found or is not readable by this token; no image will be built or pushed.")
            _write_output("publish_allowed", "false")
            _write_output("image_tag", f"{source_sha}-arm64")
            _write_summary("GHCR package was not found or was unreadable; no image was built or pushed.")
            return 0
        print(f"GHCR package lookup returned HTTP {error.code}; refusing publication", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"GHCR package lookup failed ({error}); refusing publication", file=sys.stderr)
        return 1

    try:
        versions = _versions(token) if publish else []
        allowed = validate_package_state(
            package,
            versions,
            source_sha,
            publish=publish,
            privacy_confirmed=privacy_confirmed,
        )
    except (OSError, urllib.error.HTTPError, ValueError) as error:
        print(f"GHCR package preflight failed ({error}); no image will be pushed", file=sys.stderr)
        return 1

    tag = f"{source_sha}-arm64"
    _write_output("publish_allowed", str(allowed).lower())
    _write_output("image_tag", tag)
    if allowed:
        message = "GHCR private-package checks passed; publishing the ARM64 image by full-SHA tag."
        print(message)
    else:
        message = "GHCR private-package metadata is valid; preflight only, no image will be built or pushed."
        print(message)
    _write_summary(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
