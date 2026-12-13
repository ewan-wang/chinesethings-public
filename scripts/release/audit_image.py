#!/usr/bin/env python3
"""Fail-closed, value-redacting audit of a Docker image archive and every layer."""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import sys
import tarfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO


SECRET_PATTERNS = (
    (
        "secret-private-key",
        re.compile(
            rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----\r?\n"
            rb"(?:[A-Za-z0-9+/]{32,}={0,2}\r?\n){2,}"
            rb"-----END (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----",
            re.IGNORECASE,
        ),
    ),
    ("secret-cloud-key-id", re.compile(rb"\bAKIA[0-9A-Z]{16}\b", re.IGNORECASE)),
    ("secret-github-token", re.compile(rb"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b", re.IGNORECASE)),
    (
        "secret-assignment",
        re.compile(
            rb"\b(?:[a-z0-9]+[_-])*(?:password|passwd|secret|token|api[_-]?key|access[_-]?(?:key|token)|auth[_-]?token|credential|private[_-]?key)\b[ \t]*[:=][ \t]*(?:[\"']([A-Za-z0-9+/=_-]{12,})[\"']|([A-Za-z0-9+/=_-]{20,})(?=$|[ \t,;}]))",
            re.IGNORECASE,
        ),
    ),
)
SECRET_OVERLAP = 512
SECRET_CHUNK = 1024 * 1024
DATABASE_DUMP_SUFFIXES = (".sql", ".sql.gz", ".wpress")
DATABASE_STORE_SUFFIXES = (".db", ".sqlite", ".sqlite3", ".ibd", ".ibdata")
# Known public base-image test-key locations only; other files remain scanned.
SAFE_PRIVATE_KEY_PATHS = {"etc/ssl/private/ssl-cert-snakeoil.key"}
INTERNAL_ROOTS = {"artifacts", "backup", "backups", "docs", "dumps", "k8s", "scripts"}
INTERNAL_ROOT_FILES = {
    ".dockerignore",
    ".gitignore",
    "agents.md",
    "claude.md",
    "dockerfile",
    "gemini.md",
    "readme.md",
}
THEME_SUFFIXES = {".css", ".php", ".svg"}
UNAPPROVED_THEME_MEDIA = re.compile(r"\.(?:avif|bmp|gif|ico|jpe?g|mp[34]|pdf|png|webp|woff2?|ttf|otf|zip)$", re.I)
MAX_THEME_SVG_BYTES = 4 * 1024 * 1024
UNSAFE_SVG = re.compile(
    rb"<\s*(?:script|foreignObject)\b|\bon[a-z]+\s*=|"
    rb"\bhref\s*=\s*[\"']\s*(?:https?:|//|data:|javascript:)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class AuditReport:
    layers_scanned: int
    files_scanned: int


class ImageAuditError(ValueError):
    """A content-free reason code; never includes image values or paths."""


def _safe_archive_path(name: str) -> tuple[str, ...] | None:
    path = PurePosixPath(name)
    parts = tuple(part for part in path.parts if part not in ("/", ".", ""))
    if path.is_absolute() or ".." in parts:
        return None
    return parts


def _path_categories(parts: tuple[str, ...], *, is_directory: bool) -> set[str]:
    categories: set[str] = set()
    lowered = tuple(part.casefold() for part in parts)
    if not lowered:
        return categories

    if any(part in {".git", ".hg", ".svn"} for part in lowered):
        categories.add("internal-version-control")
    if ".github" in lowered:
        categories.add("internal-ci-config")
    if any(part in {"node_modules", "__pycache__"} for part in lowered):
        categories.add("internal-development-files")
    if lowered[0] in INTERNAL_ROOTS:
        categories.add("internal-repository-directory")
    is_theme_path = len(lowered) > 1 and lowered[0] == "opt" and lowered[1] == "chinesethings-theme"
    if lowered[-1] in INTERNAL_ROOT_FILES and (len(lowered) == 1 or is_theme_path):
        categories.add("internal-repository-file")
    if any(part == ".env" or part.startswith(".env.") for part in lowered):
        categories.add("internal-environment-file")

    for index, part in enumerate(lowered[:-1]):
        if part == "wp-content" and lowered[index + 1] in {"uploads", "cache", "upgrade", "backup", "backups"}:
            if len(lowered) > index + 2 or not is_directory:
                categories.add("wordpress-user-data-directory")
        if part in {"var", "srv", "usr"} and index + 1 < len(lowered) and lowered[index + 1] in {"lib", "data"}:
            if any(item in {"mysql", "mariadb", "postgresql"} for item in lowered[index + 2 :]):
                categories.add("wordpress-database-directory")

    basename = lowered[-1]
    if basename == "wp-config.php":
        categories.add("wordpress-config")
    if basename.endswith(DATABASE_DUMP_SUFFIXES) or (
        basename.endswith(DATABASE_STORE_SUFFIXES)
        and ("wp-content" in lowered or any(part in {"mysql", "mariadb", "postgresql"} for part in lowered))
    ):
        categories.add("wordpress-database-file")
    if "wp-content" in lowered:
        wp_content_index = lowered.index("wp-content")
        data_parts = lowered[wp_content_index + 1 :]
        if any(
            segment in {"uploads", "cache", "upgrade", "backup", "backups"}
            and (index < len(data_parts) - 1 or not is_directory)
            for index, segment in enumerate(data_parts)
        ):
            categories.add("wordpress-user-data-directory")

    theme_index = next((i for i, part in enumerate(lowered) if part == "chinesethings-theme"), None)
    if theme_index is not None and not is_directory:
        suffix = PurePosixPath(basename).suffix.casefold()
        if suffix not in THEME_SUFFIXES:
            categories.add("inappropriate-theme-extension")
        if UNAPPROVED_THEME_MEDIA.search(basename):
            categories.add("inappropriate-theme-media")
    return categories


def _looks_like_secret(value: bytes) -> bool:
    value = value.strip(b"\\\"'` ").lower()
    if not value or value.endswith(b"_here") or value.startswith((b"your_", b"put_your_", b"example", b"placeholder", b"dummy", b"change", b"replace")):
        return False
    if len(value) < 12:
        return False
    counts = {byte: value.count(bytes((byte,))) for byte in set(value)}
    entropy = -sum((count / len(value)) * math.log2(count / len(value)) for count in counts.values())
    classes = sum(
        (
            any(48 <= byte <= 57 for byte in value),
            any(65 <= byte <= 90 or 97 <= byte <= 122 for byte in value),
            any(byte in b"+/=_-" for byte in value),
        )
    )
    return len(counts) >= 8 and ((entropy >= 3.2 and classes >= 2) or (len(value) >= 24 and entropy >= 4.0))


def _content_findings(stream: BinaryIO) -> set[str]:
    findings: set[str] = set()
    tail = b""
    while True:
        chunk = stream.read(SECRET_CHUNK)
        if not chunk:
            break
        window = tail + chunk
        for finding, pattern in SECRET_PATTERNS:
            if any(
                finding != "secret-assignment" or _looks_like_secret(match.group(1) or match.group(2))
                for match in pattern.finditer(window)
            ):
                findings.add(finding)
        tail = window[-SECRET_OVERLAP:]
    return findings


def _read_member(archive: tarfile.TarFile, name: str) -> bytes:
    member = archive.getmember(name)
    if not member.isfile():
        raise ImageAuditError("invalid-archive")
    stream = archive.extractfile(member)
    if stream is None:
        raise ImageAuditError("invalid-archive")
    with stream:
        return stream.read()


def _is_known_public_base_key(parts: tuple[str, ...]) -> bool:
    path = "/".join(parts).casefold()
    if path in SAFE_PRIVATE_KEY_PATHS:
        return True
    return (
        len(parts) == 4
        and parts[0].casefold() == "usr"
        and parts[1].casefold() == "lib"
        and parts[2].casefold() in {"aarch64-linux-gnu", "x86_64-linux-gnu"}
        and parts[3].casefold() == "libgnutls.so.30.40.3"
    )


def _audit_layer(layer_stream: BinaryIO) -> tuple[set[str], set[str], int]:
    categories: set[str] = set()
    findings: set[str] = set()
    files_scanned = 0
    with tarfile.open(fileobj=layer_stream, mode="r:*") as layer:
        for member in layer:
            parts = _safe_archive_path(member.name)
            if parts is None:
                categories.add("internal-unsafe-path")
                continue
            if not parts:
                continue
            path_categories = _path_categories(parts, is_directory=member.isdir())
            categories.update(path_categories)
            scope = f"root-{parts[0].casefold()}"
            if len(parts) > 1 and parts[0].casefold() in {"etc", "opt", "usr", "var"}:
                scope = f"scope-{parts[0].casefold()}-{parts[1].casefold()}"
            findings.update(f"{category}@{scope}" for category in path_categories)
            in_theme = len(parts) > 1 and parts[0].casefold() == "opt" and parts[1].casefold() == "chinesethings-theme"
            if in_theme and (member.issym() or member.islnk()):
                categories.add("inappropriate-theme-symlink")
                findings.add("inappropriate-theme-symlink@root-opt")
            if not member.isfile():
                continue
            stream = layer.extractfile(member)
            if stream is None:
                categories.add("invalid-archive")
                continue
            files_scanned += 1
            with stream:
                content_findings = _content_findings(stream)
                if _is_known_public_base_key(parts):
                    content_findings.discard("secret-private-key")
                categories.update(content_findings)
                findings.update(f"{finding}@{scope}" for finding in content_findings)
                basename = PurePosixPath(member.name).name.casefold()
                if "secret-private-key" in content_findings:
                    findings.add(f"secret-private-key-name-{basename}@{scope}")
                if "secret-assignment" in content_findings:
                    findings.add(f"secret-assignment-name-{basename}@{scope}")
                if in_theme and PurePosixPath(parts[-1]).suffix.casefold() == ".svg":
                    if member.size > MAX_THEME_SVG_BYTES:
                        categories.add("inappropriate-theme-size")
                        findings.add("inappropriate-theme-size@root-opt")
                    else:
                        stream.seek(0)
                        svg_content = stream.read(MAX_THEME_SVG_BYTES)
                        if UNSAFE_SVG.search(svg_content):
                            categories.add("inappropriate-theme-svg")
                            findings.add("inappropriate-theme-svg@root-opt")
    return categories, findings, files_scanned


def audit_image_archive(archive_path: str | Path, expected_image: str) -> AuditReport:
    """Audit image config and every filesystem layer; report no values or paths."""
    categories: set[str] = set()
    findings: set[str] = set()
    files_scanned = 0
    layers_scanned = 0
    try:
        with tarfile.open(archive_path, mode="r:*") as archive:
            outer_members = archive.getmembers()
            outer_names = [member.name for member in outer_members]
            if len(outer_names) != len(set(outer_names)) or "manifest.json" not in outer_names:
                raise ImageAuditError("invalid-archive")
            names = set(outer_names)
            manifest_bytes = _read_member(archive, "manifest.json")
            manifest_categories = _content_findings(io.BytesIO(manifest_bytes))
            categories.update(manifest_categories)
            findings.update(f"{category}@manifest" for category in manifest_categories)
            manifest = json.loads(manifest_bytes)
            if not isinstance(manifest, list) or len(manifest) != 1:
                raise ImageAuditError("expected-single-image")
            image = manifest[0]
            if not isinstance(image, dict) or expected_image not in (image.get("RepoTags") or []):
                raise ImageAuditError("expected image tag")
            config_name = image.get("Config")
            layers = image.get("Layers")
            if (
                not isinstance(config_name, str)
                or not isinstance(layers, list)
                or not layers
                or any(not isinstance(layer, str) for layer in layers)
            ):
                raise ImageAuditError("invalid-archive")
            if _safe_archive_path(config_name) is None or any(_safe_archive_path(layer) is None for layer in layers):
                raise ImageAuditError("invalid-archive")
            config_bytes = _read_member(archive, config_name)
            config_categories = _content_findings(io.BytesIO(config_bytes))
            categories.update(config_categories)
            findings.update(f"{category}@image-config" for category in config_categories)
            config = json.loads(config_bytes)
            diff_ids = config.get("rootfs", {}).get("diff_ids")
            if not isinstance(diff_ids, list) or len(layers) != len(diff_ids):
                raise ImageAuditError("invalid-archive")
            referenced_members = {"manifest.json", config_name, *layers}
            for member in outer_members:
                if member.isfile() and member.name not in referenced_members:
                    stream = archive.extractfile(member)
                    if stream is None:
                        raise ImageAuditError("invalid-archive")
                    with stream:
                        extra_categories = _content_findings(stream)
                    categories.update(extra_categories)
                    findings.update(f"{category}@archive-metadata" for category in extra_categories)
            for layer_index, layer_name in enumerate(layers):
                if not isinstance(layer_name, str) or layer_name not in names:
                    raise ImageAuditError("invalid-archive")
                layer_member = archive.getmember(layer_name)
                layer_stream = archive.extractfile(layer_member)
                if layer_stream is None:
                    raise ImageAuditError("invalid-archive")
                with layer_stream:
                    layer_categories, layer_findings, layer_files = _audit_layer(layer_stream)
                categories.update(layer_categories)
                findings.update(f"{finding}@layer-{layer_index}" for finding in layer_findings)
                files_scanned += layer_files
                layers_scanned += 1
    except ImageAuditError:
        raise
    except (OSError, tarfile.TarError, json.JSONDecodeError, KeyError, TypeError, ValueError, AttributeError):
        raise ImageAuditError("invalid-archive") from None

    if categories:
        raise ImageAuditError(",".join(sorted(findings)))
    return AuditReport(layers_scanned=layers_scanned, files_scanned=files_scanned)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--image", required=True)
    args = parser.parse_args()
    try:
        report = audit_image_archive(args.archive, args.image)
    except ImageAuditError as error:
        print(f"Image audit rejected the image (categories={error}).", file=sys.stderr)
        return 1
    print(
        "Image audit passed: "
        f"{report.layers_scanned} layers and {report.files_scanned} files checked; "
        "no prohibited secrets, WordPress data, internal files, or inappropriate assets found."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
