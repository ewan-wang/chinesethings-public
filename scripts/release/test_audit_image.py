import io
import json
import tarfile
import tempfile
import unittest
from pathlib import Path

from audit_image import ImageAuditError, audit_image_archive


IMAGE = "ghcr.io/ewan-wang/chinesethings-public:deadbeef-arm64"


def make_layer(files):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as layer:
        for name, content in files.items():
            member = tarfile.TarInfo(name)
            if name == ".":
                member.type = tarfile.DIRTYPE
                layer.addfile(member)
                continue
            data = content.encode()
            member.size = len(data)
            layer.addfile(member, io.BytesIO(data))
    return output.getvalue()


def make_docker_archive(path, layers, *, config=None, image=IMAGE):
    config_name = "image-config.json"
    layer_names = [f"layer-{index}.tar" for index in range(len(layers))]
    manifest = [{"Config": config_name, "RepoTags": [image], "Layers": layer_names}]
    config_bytes = json.dumps(
        config
        or {
            "config": {"Env": []},
            "rootfs": {"diff_ids": ["sha256:" + "0" * 64 for _ in layers]},
        }
    ).encode()
    with tarfile.open(path, mode="w") as archive:
        for name, content in [
            ("manifest.json", json.dumps(manifest).encode()),
            (config_name, config_bytes),
            *zip(layer_names, layers),
        ]:
            member = tarfile.TarInfo(name)
            member.size = len(content)
            archive.addfile(member, io.BytesIO(content))


class AuditImageTests(unittest.TestCase):
    def audit(self, layers, *, config=None, image=IMAGE):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "image.tar"
            make_docker_archive(path, layers, config=config, image=image)
            return audit_image_archive(path, IMAGE)

    def test_allows_known_public_base_image_material_without_suppressing_app_scans(self):
        report = self.audit(
            [
                make_layer(
                    {
                        "etc/ssl/private/ssl-cert-snakeoil.key": "-----BEGIN PRIVATE KEY-----\n"
                        + "A" * 48
                        + "\n"
                        + "B" * 48
                        + "\n-----END PRIVATE KEY-----",
                        "usr/lib/x86_64-linux-gnu/libgnutls.so.30.40.3": "-----BEGIN PRIVATE KEY-----\n"
                        + "A" * 48
                        + "\n"
                        + "B" * 48
                        + "\n-----END PRIVATE KEY-----",
                        "usr/src/wordpress/README.md": "Upstream WordPress release notes.",
                        "usr/src/wordpress/wp-config-sample.php": "DB_PASSWORD=password_here; define('DB_PASSWORD', 'password_here');",
                        "usr/lib/system/catalog.db": "public package metadata",
                    }
                )
            ]
        )
        self.assertEqual(report.layers_scanned, 1)

    def test_accepts_safe_layers_and_approved_theme_assets(self):
        report = self.audit(
            [
                make_layer({".": "", "usr/bin/php": "binary placeholder"}),
                make_layer(
                    {
                        "opt/chinesethings-theme/index.php": "<?php echo 'hello';",
                        "opt/chinesethings-theme/assets/home-study.svg": "<svg></svg>",
                    }
                ),
            ]
        )
        self.assertEqual(report.layers_scanned, 2)

    def test_scans_secret_content_in_every_layer_without_disclosing_it(self):
        with self.assertRaises(ImageAuditError) as caught:
            self.audit(
                [
                    make_layer(
                        {
                            "var/lib/app/config": "-----BEGIN PRIVATE KEY-----\n"
                            + "A" * 48
                            + "\n"
                            + "B" * 48
                            + "\n-----END PRIVATE KEY-----"
                        }
                    )
                ]
            )
        self.assertIn("secret-private-key@scope-var-lib@layer-0", str(caught.exception))
        self.assertNotIn("top-secret-value", str(caught.exception))
        self.assertNotIn("var/lib/app/config", str(caught.exception))

    def test_scans_image_configuration_for_secret_values(self):
        config = {
            "config": {"Env": ["API_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123456789"]},
            "rootfs": {"diff_ids": ["sha256:" + "0" * 64]},
        }
        with self.assertRaisesRegex(ImageAuditError, "secret-github-token@image-config"):
            self.audit([make_layer({})], config=config)

    def test_detects_named_secret_assignments_without_disclosing_values(self):
        secret = "API_TOKEN=confidential-value-987654"
        with self.assertRaises(ImageAuditError) as caught:
            self.audit([make_layer({"opt/chinesethings-theme/config.php": secret})])
        self.assertIn("secret-assignment@scope-opt-chinesethings-theme@layer-0", str(caught.exception))
        self.assertNotIn("confidential-value-987654", str(caught.exception))

    def test_rejects_wordpress_uploads_and_database_files(self):
        for path in (
            "var/www/html/wp-content/uploads/photo.jpg",
            "var/lib/mysql/site.sql",
            "var/www/html/wp-content/database.db",
            "var/www/html/wp-config.php",
        ):
            with self.subTest(path=path), self.assertRaisesRegex(ImageAuditError, "wordpress-"):
                self.audit([make_layer({path: "fixture data"})])

    def test_rejects_repository_and_operations_files(self):
        for path in (
            "opt/chinesethings-theme/.git/config",
            "opt/chinesethings-theme/.github/workflows/release.yml",
            "opt/chinesethings-theme/README.md",
        ):
            with self.subTest(path=path), self.assertRaisesRegex(ImageAuditError, "internal-"):
                self.audit([make_layer({path: "internal source"})])

    def test_rejects_unapproved_theme_media_but_allows_svg_art(self):
        with self.assertRaisesRegex(ImageAuditError, "inappropriate-theme-media"):
            self.audit([make_layer({"opt/chinesethings-theme/assets/photo.jpg": "image"})])

    def test_rejects_active_or_remote_svg_content(self):
        for content in (
            '<svg><script>alert(1)</script></svg>',
            '<svg><image href="https://example.invalid/asset.png"/></svg>',
        ):
            with self.subTest(content=content), self.assertRaisesRegex(
                ImageAuditError, "inappropriate-theme-svg"
            ):
                self.audit([make_layer({"opt/chinesethings-theme/assets/scene.svg": content})])

    def test_rejects_theme_asset_symlinks(self):
        output = io.BytesIO()
        with tarfile.open(fileobj=output, mode="w") as layer:
            member = tarfile.TarInfo("opt/chinesethings-theme/assets/scene.svg")
            member.type = tarfile.SYMTYPE
            member.linkname = "/etc/passwd"
            layer.addfile(member)
        with self.assertRaisesRegex(ImageAuditError, "inappropriate-theme-symlink"):
            self.audit([output.getvalue()])

    def test_requires_exact_image_tag_in_archive(self):
        with self.assertRaisesRegex(ImageAuditError, "expected image tag"):
            self.audit([make_layer({})], image="ghcr.io/ewan-wang/other:deadbeef-arm64")


if __name__ == "__main__":
    unittest.main()
