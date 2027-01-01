from __future__ import annotations

import json
import re
from dataclasses import dataclass
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

from app.version import APP_VERSION

GITHUB_REPOSITORY = "TEnderMx/CMMS-MA-Capital"
RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPOSITORY}/releases/latest"
RELEASE_ASSET = "Capital Biomedical Toolkit.zip"
_VERSION_PATTERN = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)$")


@dataclass(frozen=True)
class UpdateRelease:
    version: str
    tag_name: str
    download_url: str
    checksum_url: str


def _version_tuple(value: str) -> tuple[int, int, int]:
    match = _VERSION_PATTERN.fullmatch(value.strip())
    if not match:
        raise ValueError(f"Invalid application version: {value}")
    return tuple(int(part) for part in match.groups())


def latest_update(current_version: str = APP_VERSION) -> UpdateRelease | None:
    request = Request(
        RELEASE_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Capital-Group-Biomedical-Toolkit",
        },
    )
    with urlopen(request, timeout=12) as response:
        payload = json.loads(response.read(1_000_001).decode("utf-8"))
    if not isinstance(payload, dict) or payload.get("draft") or payload.get("prerelease"):
        raise ValueError("GitHub did not return a published stable release.")
    tag_name = payload.get("tag_name")
    if not isinstance(tag_name, str):
        raise ValueError("The latest GitHub release has no version tag.")
    if _version_tuple(tag_name) <= _version_tuple(current_version):
        return None

    assets = payload.get("assets")
    if not isinstance(assets, list):
        raise ValueError("The latest release does not contain downloadable assets.")
    expected_path = f"/{GITHUB_REPOSITORY}/releases/download/"
    assets_by_name = {
        asset.get("name"): asset.get("browser_download_url")
        for asset in assets
        if isinstance(asset, dict)
    }
    archive_url = assets_by_name.get(RELEASE_ASSET)
    checksum_url = assets_by_name.get(f"{RELEASE_ASSET}.sha256")
    for url in (archive_url, checksum_url):
        parsed = urlparse(url or "")
        if (
            parsed.scheme != "https"
            or parsed.hostname != "github.com"
            or not unquote(parsed.path).startswith(expected_path)
        ):
            raise ValueError("The latest release is missing a trusted app archive or checksum.")
    return UpdateRelease(tag_name.lstrip("v"), tag_name, archive_url, checksum_url)
