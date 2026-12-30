#!/usr/bin/env python3
"""Prune obsolete Windows installer assets from GitHub Releases.

Policy:
 - Keep exactly the latest three semantic-version stable releases.
- On those retained releases, delete only non-canonical Windows .exe assets.
  The canonical installer is Nexstep-Setup-<version>.exe.
- On older stable releases, delete all Windows .exe assets and stale
  electron-builder update metadata (latest*.yml and *.blockmap).
- Never delete the Release itself, release notes, Git tags, source archives,
  the optional companion extension ZIP, or checksum files.
- Never touch draft releases, prereleases, or non-semver tags.

Uses the GitHub REST API with urllib so it works with either GH_TOKEN or
GITHUB_TOKEN in GitHub Actions. Deletes are idempotent: HTTP 404 means the
asset is already gone and is treated as success.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from typing import Any, NamedTuple
from urllib import error, parse, request

import yaml

STABLE_TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
LATEST_YML_RE = re.compile(r"^latest(?:[-_.].*)?\.ya?ml$", re.IGNORECASE)
BLOCKMAP_RE = re.compile(r"\.blockmap$", re.IGNORECASE)

DEFAULT_REPO = "LINK01LI/Nexstep"
DEFAULT_API_URL = "https://api.github.com"
DEFAULT_UPLOAD_API_URL = "https://uploads.github.com"
PER_PAGE = 100
KEEP_STABLE_RELEASES = 3


class AssetDeletion(NamedTuple):
    """One release asset scheduled for deletion."""

    tag: str
    release_id: int
    asset_id: int
    asset_name: str
    reason: str


class AssetRename(NamedTuple):
    """Rename a retained legacy NSIS installer without re-uploading user files."""

    tag: str
    release_id: int
    asset_id: int
    old_name: str
    new_name: str


class AssetUpload(NamedTuple):
    """Generated release metadata, never a new executable or user document."""

    tag: str
    release_id: int
    name: str
    data: bytes


class AssetDigest(NamedTuple):
    """Verified public installer size and hashes, computed without retaining its bytes."""

    size: int
    sha256: str
    sha512: str


def canonical_installer_name(tag: str) -> str | None:
    match = STABLE_TAG_RE.fullmatch(tag.strip())
    if not match:
        return None
    version = ".".join(match.groups())
    return f"Nexstep-Setup-{version}.exe"


def legacy_nsis_name(tag: str, asset_name: str) -> str | None:
    """Recognize this repository's historic assisted-installer asset, never portable EXEs."""
    match = STABLE_TAG_RE.fullmatch(tag.strip())
    if not match:
        return None
    version = ".".join(match.groups())
    return asset_name if asset_name in {
        f"Nexstep.Setup.{version}.exe",
        f"Nexstep Setup {version}.exe",
        f"Setup.{version}.exe",
    } else None

def parse_stable_version(tag: object) -> tuple[int, int, int] | None:
    """Return the numeric semantic version for a strict stable tag, else None."""

    if not isinstance(tag, str):
        return None
    match = STABLE_TAG_RE.fullmatch(tag.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def is_stable_release(release: dict[str, Any]) -> bool:
    """A stable release is published, non-prerelease, and has a strict semver tag."""

    if release.get("draft", False) or release.get("prerelease", False):
        return False
    return parse_stable_version(release.get("tag_name")) is not None


def is_windows_installer_asset(name: str) -> bool:
    """All Windows executables are treated as application installers."""

    return name.lower().endswith(".exe")


def is_update_metadata_asset(name: str) -> bool:
    """Identify electron-builder update metadata and differential blockmaps."""

    return bool(LATEST_YML_RE.fullmatch(name) or BLOCKMAP_RE.search(name))


def plan_release_cleanup(
    releases: Sequence[dict[str, Any]],
    *,
    keep: int = KEEP_STABLE_RELEASES,
) -> tuple[list[AssetDeletion], list[AssetRename], list[str]]:
    """Plan asset-only cleanup without mutating any Release object.

    Returns (deletions, retained_tags). Only the latest keep semantic stable
    tags retain installers; current_tag is deliberately not an exception.
    """

    if keep < 1:
        raise ValueError("keep must be at least 1")

    stable_releases = [release for release in releases if is_stable_release(release)]
    ranked = sorted(
        stable_releases,
        key=lambda release: (
            parse_stable_version(release.get("tag_name")) or (0, 0, 0),
            int(release.get("id", 0)),
        ),
        reverse=True,
    )

    retained_tags = [str(release["tag_name"]) for release in ranked[:keep]]
    retained_set = set(retained_tags)
    for release in ranked[:keep]:
        tag = str(release["tag_name"])
        names = {str(asset.get("name") or "") for asset in release.get("assets") or []}
        if canonical_installer_name(tag) not in names and not any(
            legacy_nsis_name(tag, name) for name in names
        ):
            raise RuntimeError(f"{tag} has no recognizable NSIS installer; refusing cleanup")

    renames: list[AssetRename] = []
    deletions: list[AssetDeletion] = []
    for release in ranked:
        tag = str(release["tag_name"])
        canonical = canonical_installer_name(tag)
        is_retained = tag in retained_set
        assets = release.get("assets") or []
        names = {str(asset.get("name") or "") for asset in assets}
        if is_retained and canonical not in names:
            legacy = [
                asset for asset in assets
                if legacy_nsis_name(tag, str(asset.get("name") or ""))
            ]
            if len(legacy) > 1:
                raise RuntimeError(f"{tag} has multiple legacy NSIS installers; manual review required")
            if legacy:
                renames.append(AssetRename(
                    tag, int(release["id"]), int(legacy[0]["id"]),
                    str(legacy[0]["name"]), canonical,
                ))
                names.add(canonical)
        rename_ids = {rename.asset_id for rename in renames}
        for asset in assets:
            name = str(asset.get("name") or "")
            if int(asset["id"]) in rename_ids:
                continue
            installer = is_windows_installer_asset(name)
            metadata = is_update_metadata_asset(name)
            if not installer and not metadata:
                continue
            if is_retained:
                # Keep only canonical-named update metadata alongside the installer.
                if not installer and name in {"latest.yml", f"{canonical}.blockmap"}:
                    continue
                if installer and name == canonical:
                    continue
                reason = "non-canonical Windows installer" if installer else "legacy update metadata"
            else:
                reason = "Windows installer" if installer else "stale update metadata"
            deletions.append(
                AssetDeletion(
                    tag=tag,
                    release_id=int(release.get("id", 0)),
                    asset_id=int(asset["id"]),
                    asset_name=name,
                    reason=reason,
                )
            )

    return deletions, renames, retained_tags


class GitHubClient:
    """Small GitHub Releases REST client using only the standard library."""

    def __init__(
        self,
        repo: str,
        *,
        token: str | None = None,
        api_url: str = DEFAULT_API_URL,
        timeout: float = 30.0,
    ) -> None:
        if not re.fullmatch(r"[^/\s]+/[^/\s]+", repo):
            raise ValueError(f"invalid repository {repo!r}; expected OWNER/REPO")
        self.repo = repo
        self.token = token
        self.api_url = api_url.rstrip("/")
        parsed_api = parse.urlsplit(self.api_url)
        self.upload_api_url = (
            DEFAULT_UPLOAD_API_URL
            if parsed_api.netloc == "api.github.com"
            else self.api_url
        )
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "nexstep-release-asset-pruner",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        allow_404: bool = False,
    ) -> tuple[int, Any]:
        url = f"{self.api_url}{path}"
        req = request.Request(url, method=method, headers=self._headers())
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                status = int(response.status)
                payload = response.read()
        except error.HTTPError as exc:
            if allow_404 and exc.code == 404:
                return 404, None
            detail = exc.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(
                f"GitHub API {method} {path} failed with HTTP {exc.code}: {detail}"
            ) from exc
        except error.URLError as exc:
            raise RuntimeError(f"GitHub API {method} {path} failed: {exc.reason}") from exc
        if not payload:
            return status, None
        try:
            return status, json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"GitHub API {method} {path} returned invalid JSON") from exc

    def list_releases(self) -> list[dict[str, Any]]:
        """Fetch every release page; stop on the first short/empty page."""

        releases: list[dict[str, Any]] = []
        page = 1
        while True:
            query = parse.urlencode({"per_page": PER_PAGE, "page": page})
            _, data = self._request("GET", f"/repos/{self.repo}/releases?{query}")
            if not isinstance(data, list):
                raise TypeError("GitHub Releases API returned a non-list response")
            releases.extend(item for item in data if isinstance(item, dict))
            if len(data) < PER_PAGE:
                break
            page += 1
        return releases

    def stream_asset_digests(self, asset: dict[str, Any]) -> AssetDigest:
        """Stream public bytes to hashes; never hold a full installer in memory."""
        url = str(asset.get("browser_download_url") or "")
        if not url:
            raise RuntimeError("installer has no browser_download_url; refusing cleanup")
        expected_size = int(asset.get("size") or 0)
        if expected_size < 1:
            raise RuntimeError("installer has no positive size; refusing cleanup")
        sha256 = hashlib.sha256()
        sha512 = hashlib.sha512()
        size = 0
        req = request.Request(url, headers={**self._headers(), "Accept": "application/octet-stream"})
        try:
            with request.urlopen(req, timeout=120) as response:
                while chunk := response.read(1024 * 1024):
                    size += len(chunk)
                    if size > expected_size:
                        raise RuntimeError("installer exceeds its API-declared size")
                    sha256.update(chunk)
                    sha512.update(chunk)
        except (error.HTTPError, error.URLError) as exc:
            # Authenticated asset API follows the public download redirect.
            asset_id = int(asset.get("id") or 0)
            if asset_id < 1:
                raise RuntimeError("download failed without an API asset id") from exc
            sha256 = hashlib.sha256()
            sha512 = hashlib.sha512()
            size = 0
            curl = shutil.which("curl")
            if not curl:
                raise RuntimeError("download failed and curl is unavailable") from exc
            api = f"{self.api_url}/repos/{self.repo}/releases/assets/{asset_id}"
            command = [curl, "--fail", "--silent", "--show-error", "--location",
                "--connect-timeout", "20", "--max-time", "300", "--speed-time", "30",
                "--speed-limit", "1024", "--header", "Accept: application/octet-stream"]
            if self.token:
                command.extend(["--header", f"Authorization: Bearer {self.token}"])
            command.extend(["--output", "-", api])
            with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                assert proc.stdout is not None
                for chunk in iter(lambda: proc.stdout.read(1024 * 1024), b""):
                    size += len(chunk)
                    if size > expected_size:
                        proc.kill()
                        raise RuntimeError("installer exceeds its API-declared size")
                    sha256.update(chunk)
                    sha512.update(chunk)
                _, stderr = proc.communicate(timeout=30)
                if proc.returncode != 0:
                    raise RuntimeError(f"asset download failed: {stderr.decode(errors='replace')[:300]}")
        if size != expected_size:
            raise RuntimeError(f"installer size {size} != API size {expected_size}")
        actual_sha256 = sha256.hexdigest()
        expected_sha256 = str(asset.get("digest") or "").removeprefix("sha256:")
        if expected_sha256 and actual_sha256 != expected_sha256:
            raise RuntimeError("installer SHA-256 does not match the GitHub asset digest")
        return AssetDigest(size, actual_sha256, base64.b64encode(sha512.digest()).decode("ascii"))

    def delete_asset(self, asset_id: int) -> bool:
        """Delete one asset; return False when it was already absent (404)."""

        status, _ = self._request(
            "DELETE",
            f"/repos/{self.repo}/releases/assets/{asset_id}",
            allow_404=True,
        )
        return status != 404

    def rename_asset(self, rename: AssetRename) -> None:
        """Use GitHub's metadata-only asset edit; no executable bytes are modified."""
        url = f"{self.api_url}/repos/{self.repo}/releases/assets/{rename.asset_id}"
        payload = json.dumps({"name": rename.new_name}).encode("utf-8")
        req = request.Request(url, data=payload, method="PATCH", headers=self._headers())
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                response.read()
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"rename {rename.old_name} failed: HTTP {exc.code}: {detail}") from exc

    def upload_asset(self, upload: AssetUpload, *, replace: bool = False) -> None:
        """Upload only generated metadata; avoid replacing an existing asset by default."""
        if replace:
            _, assets = self._request("GET", f"/repos/{self.repo}/releases/{upload.release_id}/assets?per_page=100")
            if not isinstance(assets, list):
                raise RuntimeError(f"cannot list assets before replacing {upload.name}")
            for asset in assets:
                if asset.get("name") == upload.name:
                    self.delete_asset(int(asset["id"]))
        url = f"{self.upload_api_url}/repos/{self.repo}/releases/{upload.release_id}/assets?{parse.urlencode({'name': upload.name})}"
        headers = {**self._headers(), "Content-Type": "application/octet-stream"}
        req = request.Request(url, data=upload.data, method="POST", headers=headers)
        try:
            with request.urlopen(req, timeout=self.timeout) as response:
                response.read()
        except error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
            raise RuntimeError(f"upload {upload.name} failed: HTTP {exc.code}: {detail}") from exc


def prepare_metadata_uploads(
    releases: Sequence[dict[str, Any]],
    retained_tags: Sequence[str],
    renames: Sequence[AssetRename],
    *,
    download: Any,
) -> tuple[list[AssetUpload], list[AssetDeletion]]:
    """Stream legacy installers to hashes; complete current releases are skipped."""
    rename_by_tag = {item.tag: item for item in renames}
    uploads: list[AssetUpload] = []
    extra_deletions: list[AssetDeletion] = []
    for release in releases:
        tag = str(release.get("tag_name") or "")
        if tag not in retained_tags:
            continue
        assets = release.get("assets") or []
        canonical = canonical_installer_name(tag)
        asset = next((item for item in assets if item.get("name") == canonical or (tag in rename_by_tag and int(item["id"]) == rename_by_tag[tag].asset_id)), None)
        if asset is None:
            continue
        asset_names = {str(item.get("name") or "") for item in assets}
        if {"latest.yml", f"{canonical}.blockmap"}.issubset(asset_names):
            continue  # Complete current-format releases need no large installer download.
        installer = download(asset)
        version = tag.removeprefix("v")
        digest = installer.sha512
        latest = yaml.safe_dump({
            "version": version,
            "files": [{"url": canonical, "sha512": digest, "size": installer.size}],
            "path": canonical,
            "sha512": digest,
        }, sort_keys=False, allow_unicode=True).encode("utf-8")
        uploads.append(AssetUpload(tag, int(release["id"]), "latest.yml", latest))
        checksums = f"{installer.sha256}  {canonical}\n".encode("ascii")
        uploads.append(AssetUpload(tag, int(release["id"]), "SHA256SUMS.txt", checksums))
        # upload_asset(replace=True) already removes the old checksum by asset id.
        # Do not enqueue a second delete against the newly uploaded replacement.
    return uploads, extra_deletions


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Remove obsolete Windows installer and update metadata assets from "
            "GitHub Releases without deleting Releases or Git tags."
        )
    )
    parser.add_argument(
        "--repo",
        default=os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO,
        help="GitHub repository in OWNER/REPO form (default: GITHUB_REPOSITORY or "
        f"{DEFAULT_REPO})",
    )
    parser.add_argument(
        "--keep",
        type=int,
        default=KEEP_STABLE_RELEASES,
        help=f"Number of latest semantic stable releases to retain (default: "
        f"{KEEP_STABLE_RELEASES})",
    )
    parser.add_argument(
        "--current-tag",
        default=None,
        help="Accepted for workflow compatibility; never overrides the three-version limit",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List planned asset deletions without sending any DELETE requests",
    )
    parser.add_argument(
        "--api-url",
        default=os.environ.get("GITHUB_API_URL") or DEFAULT_API_URL,
        help=f"GitHub REST API base URL (default: {DEFAULT_API_URL})",
    )
    parser.add_argument(
        "--token",
        default=None,
        help="GitHub token (prefer GH_TOKEN or GITHUB_TOKEN environment variables)",
    )
    return parser


def prepare_main_metadata_uploads(
    releases: Sequence[dict[str, Any]],
    retained_tags: Sequence[str],
    renames: Sequence[AssetRename],
    *,
    download: Any,
) -> list[AssetUpload]:
    """Build only needed YAML/checksum uploads; no executable is ever uploaded."""
    uploads, extra_deletions = prepare_metadata_uploads(
        releases, retained_tags, renames, download=download,
    )
    if extra_deletions:
        raise AssertionError("legacy metadata deletion must be part of the planned asset list")
    return uploads


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.keep < 1:
        parser.error("--keep must be at least 1")

    token = args.token or os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    try:
        client = GitHubClient(
            args.repo,
            token=token,
            api_url=args.api_url,
        )
        releases = client.list_releases()
        deletions, renames, retained_tags = plan_release_cleanup(
            releases,
            keep=args.keep,
        )
        uploads = prepare_main_metadata_uploads(
            releases, retained_tags, renames, download=client.stream_asset_digests,
        )
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    ordered_retained = sorted(
        retained_tags,
        key=lambda tag: parse_stable_version(tag) or (0, 0, 0),
        reverse=True,
    )
    print(f"Retained stable releases: {', '.join(ordered_retained) or '(none)'}")
    if not deletions and not renames:
        print("No obsolete release assets found.")
        return 0

    if args.dry_run:
        for rename in renames:
            print(f"[dry-run] would rename {rename.tag}/{rename.old_name} -> {rename.new_name}")
        for upload in uploads:
            print(f"[dry-run] would refresh {upload.tag}/{upload.name} ({len(upload.data)} bytes)")
        for deletion in deletions:
            print(
                f"[dry-run] would delete {deletion.tag}/{deletion.asset_name} "
                f"(asset {deletion.asset_id}; {deletion.reason})"
            )
        print(f"Dry run complete: {len(deletions)} asset(s) would be deleted.")
        return 0

    for rename in renames:
        client.rename_asset(rename)
        print(f"Renamed {rename.tag}/{rename.old_name} -> {rename.new_name}")
    # Keep old update metadata alive until its replacement has uploaded successfully.
    for upload in uploads:
        try:
            client.upload_asset(upload, replace=True)
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            print(f"error: metadata upload failed; no installer assets deleted: {exc}", file=sys.stderr)
            return 1
        print(f"Refreshed {upload.tag}/{upload.name}")
    deleted = 0
    for deletion in deletions:
        try:
            removed = client.delete_asset(deletion.asset_id)
        except (OSError, RuntimeError, TypeError, ValueError) as exc:
            print(
                f"error: failed to delete {deletion.tag}/{deletion.asset_name} "
                f"(asset {deletion.asset_id}): {exc}",
                file=sys.stderr,
            )
            return 1
        if removed:
            deleted += 1
            print(
                f"Deleted {deletion.tag}/{deletion.asset_name} "
                f"(asset {deletion.asset_id}; {deletion.reason})"
            )
        else:
            print(
                f"Already absent (404): {deletion.tag}/{deletion.asset_name} "
                f"(asset {deletion.asset_id})"
            )
    print(f"Cleanup complete: {deleted} asset(s) deleted, {len(deletions) - deleted} absent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
