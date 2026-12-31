#!/usr/bin/env python3
"""Prune obsolete installer assets from GitHub Releases.

Policy:
 - Keep exactly the latest three semantic-version stable releases.
 - On those retained releases, keep only canonical user-facing installers:
   Nexstep-Setup-<version>.exe, Nexstep-<version>-x86_64.AppImage and
   Nexstep_<version>_amd64.deb. Technical assets live in separate <tag>-assets
   prereleases, never on user pages.
 - On older stable releases, delete all Windows/Linux installers and technical assets.
 - Never delete the Release itself, release notes, Git tags or source archives.
 - Never touch draft releases, prereleases, or non-semver tags.

Uses the GitHub REST API with urllib so it works with either GH_TOKEN or
GITHUB_TOKEN in GitHub Actions. Deletes are idempotent: HTTP 404 means the
asset is already gone and is treated as success.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Sequence
from typing import Any, NamedTuple
from urllib import error, parse, request

STABLE_TAG_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
LATEST_YML_RE = re.compile(r"^latest(?:[-_.].*)?\.ya?ml$", re.IGNORECASE)
BLOCKMAP_RE = re.compile(r"\.blockmap$", re.IGNORECASE)
TECHNICAL_ASSET_NAMES = {"SHA256SUMS.txt", "Nexstep-Edge-Extension.zip"}
LINUX_INSTALLER_EXTENSIONS = (".appimage", ".deb")

DEFAULT_REPO = "LINK01LI/Nexstep"
DEFAULT_API_URL = "https://api.github.com"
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


def canonical_installer_name(tag: str) -> str | None:
    match = STABLE_TAG_RE.fullmatch(tag.strip())
    if not match:
        return None
    version = ".".join(match.groups())
    return f"Nexstep-Setup-{version}.exe"


def canonical_linux_installer_names(tag: str) -> tuple[str, str] | None:
    """Return the canonical (AppImage, deb) names emitted by electron-builder."""
    match = STABLE_TAG_RE.fullmatch(tag.strip())
    if not match:
        return None
    version = ".".join(match.groups())
    return (
        f"Nexstep-{version}-x86_64.AppImage",
        f"Nexstep_{version}_amd64.deb",
    )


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


def is_linux_installer_asset(name: str) -> bool:
    """Treat Linux application packages as installers, never metadata sidecars."""

    return name.lower().endswith(LINUX_INSTALLER_EXTENSIONS)


def is_update_metadata_asset(name: str) -> bool:
    """Identify technical files that must stay off user-facing stable Releases."""

    return name in TECHNICAL_ASSET_NAMES or bool(
        LATEST_YML_RE.fullmatch(name) or BLOCKMAP_RE.search(name)
    )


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
        canonical = canonical_installer_name(tag)
        linux_names = canonical_linux_installer_names(tag) or ()
        has_windows = canonical in names or any(
            legacy_nsis_name(tag, name) for name in names
        )
        has_linux = any(name in names for name in linux_names)
        if not has_windows and not has_linux:
            raise RuntimeError(
                f"{tag} has no recognizable Windows or Linux installer; refusing cleanup"
            )

    renames: list[AssetRename] = []
    deletions: list[AssetDeletion] = []
    for release in ranked:
        tag = str(release["tag_name"])
        canonical = canonical_installer_name(tag)
        linux_names = set(canonical_linux_installer_names(tag) or ())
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
            windows_installer = is_windows_installer_asset(name)
            linux_installer = is_linux_installer_asset(name)
            installer = windows_installer or linux_installer
            metadata = is_update_metadata_asset(name)
            if not installer and not metadata:
                continue
            if is_retained:
                if windows_installer and name == canonical:
                    continue
                if linux_installer and name in linux_names:
                    continue
                if windows_installer:
                    reason = "non-canonical Windows installer"
                elif linux_installer:
                    reason = "non-canonical Linux installer"
                else:
                    reason = "technical asset on user-facing Release"
            else:
                if windows_installer:
                    reason = "Windows installer"
                elif linux_installer:
                    reason = "Linux installer"
                else:
                    reason = "stale update metadata"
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

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Remove obsolete Windows/Linux installer and update metadata assets from "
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
