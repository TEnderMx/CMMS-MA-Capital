from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from app.update import latest_update


class UpdateCheckTests(unittest.TestCase):
    def _response(self, payload: dict):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return None

            def read(self, _limit):
                return json.dumps(payload).encode("utf-8")

        return Response()

    @staticmethod
    def _release(tag: str) -> dict:
        prefix = "https://github.com/TEnderMx/CMMS-MA-Capital/releases/download/"
        return {
            "tag_name": tag,
            "draft": False,
            "prerelease": False,
            "assets": [
                {
                    "name": "Capital Biomedical Toolkit.zip",
                    "browser_download_url": prefix + tag + "/Capital%20Biomedical%20Toolkit.zip",
                },
                {
                    "name": "Capital Biomedical Toolkit.zip.sha256",
                    "browser_download_url": prefix + tag + "/Capital%20Biomedical%20Toolkit.zip.sha256",
                },
            ],
        }

    def test_detects_newer_release_and_verified_assets(self):
        with patch("app.update.urlopen", return_value=self._response(self._release("v1.2.0"))):
            release = latest_update("1.1.9")
        self.assertEqual(release.version, "1.2.0")
        self.assertTrue(release.download_url.endswith(".zip"))
        self.assertTrue(release.checksum_url.endswith(".sha256"))

    def test_returns_none_for_same_or_older_release(self):
        with patch("app.update.urlopen", return_value=self._response(self._release("v1.1.9"))):
            self.assertIsNone(latest_update("1.1.9"))

    def test_rejects_release_assets_outside_repository_releases(self):
        release = self._release("v1.2.0")
        release["assets"][0]["browser_download_url"] = "https://attacker.example/app.zip"
        with patch("app.update.urlopen", return_value=self._response(release)):
            with self.assertRaisesRegex(ValueError, "trusted app archive"):
                latest_update("1.1.9")


if __name__ == "__main__":
    unittest.main()
