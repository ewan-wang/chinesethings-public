import unittest

from check_ghcr_package import REPOSITORY, validate_package_state


class CheckGhcrPackageTests(unittest.TestCase):
    def setUp(self):
        self.package = {
            "visibility": "private",
            "repository": {"full_name": REPOSITORY},
        }
        self.source_sha = "a" * 40

    def test_allows_confirmed_private_package_and_unused_full_sha_tag(self):
        allowed = validate_package_state(
            self.package,
            [],
            self.source_sha,
            publish=True,
            privacy_confirmed=True,
        )
        self.assertTrue(allowed)

    def test_preflight_only_never_authorizes_a_publish(self):
        allowed = validate_package_state(
            self.package,
            [],
            self.source_sha,
            publish=False,
            privacy_confirmed=False,
        )
        self.assertFalse(allowed)

    def test_rejects_public_package(self):
        package = {**self.package, "visibility": "public"}
        with self.assertRaisesRegex(ValueError, "private visibility"):
            validate_package_state(
                package, [], self.source_sha, publish=True, privacy_confirmed=True
            )

    def test_rejects_package_linked_to_another_repository(self):
        package = {**self.package, "repository": {"full_name": "someone/else"}}
        with self.assertRaisesRegex(ValueError, "linked to the reviewed"):
            validate_package_state(
                package, [], self.source_sha, publish=True, privacy_confirmed=True
            )

    def test_requires_manual_confirmation_of_package_access_settings(self):
        with self.assertRaisesRegex(ValueError, "access/inheritance settings"):
            validate_package_state(
                self.package, [], self.source_sha, publish=True, privacy_confirmed=False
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
                privacy_confirmed=True,
            )

    def test_rejects_non_full_commit_sha(self):
        with self.assertRaisesRegex(ValueError, "full lowercase Git SHA"):
            validate_package_state(
                self.package, [], "deadbeef", publish=True, privacy_confirmed=True
            )


if __name__ == "__main__":
    unittest.main()
