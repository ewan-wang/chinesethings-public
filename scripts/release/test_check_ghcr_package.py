import unittest

from check_ghcr_package import OWNER, PACKAGE, REPOSITORY, validate_package_state


class CheckGhcrPackageTests(unittest.TestCase):
    def setUp(self):
        self.package = {
            "name": PACKAGE,
            "package_type": "container",
            "owner": {"login": OWNER},
            "visibility": "public",
            "repository": {"full_name": REPOSITORY},
        }
        self.source_sha = "a" * 40

    def test_allows_confirmed_public_package_and_unused_full_sha_tag(self):
        allowed = validate_package_state(
            self.package,
            [],
            self.source_sha,
            publish=True,
            public_access_confirmed=True,
        )
        self.assertTrue(allowed)

    def test_preflight_only_never_authorizes_a_publish(self):
        allowed = validate_package_state(
            self.package,
            [],
            self.source_sha,
            publish=False,
            public_access_confirmed=False,
        )
        self.assertFalse(allowed)

    def test_rejects_private_package(self):
        package = {**self.package, "visibility": "private"}
        with self.assertRaisesRegex(ValueError, "public visibility"):
            validate_package_state(
                package, [], self.source_sha, publish=True, public_access_confirmed=True
            )

    def test_rejects_wrong_package_name(self):
        package = {**self.package, "name": "other-image"}
        with self.assertRaisesRegex(ValueError, "exact GHCR package"):
            validate_package_state(
                package, [], self.source_sha, publish=True, public_access_confirmed=True
            )

    def test_rejects_wrong_package_owner(self):
        package = {**self.package, "owner": {"login": "someone-else"}}
        with self.assertRaisesRegex(ValueError, "exact package owner"):
            validate_package_state(
                package, [], self.source_sha, publish=True, public_access_confirmed=True
            )

    def test_rejects_non_container_package(self):
        package = {**self.package, "package_type": "npm"}
        with self.assertRaisesRegex(ValueError, "container package"):
            validate_package_state(
                package, [], self.source_sha, publish=True, public_access_confirmed=True
            )

    def test_rejects_package_linked_to_another_repository(self):
        package = {**self.package, "repository": {"full_name": "someone/else"}}
        with self.assertRaisesRegex(ValueError, "linked to the reviewed"):
            validate_package_state(
                package, [], self.source_sha, publish=True, public_access_confirmed=True
            )

    def test_requires_manual_confirmation_of_public_access_settings(self):
        with self.assertRaisesRegex(ValueError, "public access settings"):
            validate_package_state(
                self.package, [], self.source_sha, publish=True, public_access_confirmed=False
            )

    def test_refuses_to_overwrite_an_existing_sha_tag(self):
        versions = [
            {"metadata": {"container": {"tags": [f"{self.source_sha}-arm64"]}}}
        ]
        with self.assertRaisesRegex(ValueError, "already exists"):
            validate_package_state(
                self.package,
                versions,
                self.source_sha,
                publish=True,
                public_access_confirmed=True,
            )

    def test_rejects_non_full_commit_sha(self):
        with self.assertRaisesRegex(ValueError, "full lowercase Git SHA"):
            validate_package_state(
                self.package, [], "deadbeef", publish=True, public_access_confirmed=True
            )


if __name__ == "__main__":
    unittest.main()
