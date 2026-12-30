"""Tests for scripts/prune_github_releases.py asset-only release cleanup."""

from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import re
import sys
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import ModuleType
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "prune_github_releases.py"
REPO = "LINK01LI/Nexstep"


def _load_prune_module() -> ModuleType:
    module_name = "prune_github_releases_under_test"
    spec = importlib.util.spec_from_file_location(module_name, SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


prune = _load_prune_module()


def test_public_release_uploads_use_github_binary_upload_origin() -> None:
    client = prune.GitHubClient(REPO)
    assert client.upload_api_url == "https://uploads.github.com"
    enterprise = prune.GitHubClient(REPO, api_url="https://github.example.test/api/v3")
    assert enterprise.upload_api_url == "https://github.example.test/api/v3"
    local = prune.GitHubClient(REPO, api_url="http://127.0.0.1:1234")
    assert local.upload_api_url == "http://127.0.0.1:1234"


def test_streamed_asset_digest_validates_size_and_github_sha256(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = b"public-installer-chunks" * 1000
    digest = hashlib.sha256(data).hexdigest()

    class Chunks:
        def __init__(self, payload: bytes):
            self.payload = payload
            self.offset = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self, _size: int) -> bytes:
            chunk = self.payload[self.offset:self.offset + 127]
            self.offset += len(chunk)
            return chunk

    asset = {
        "size": len(data),
        "digest": f"sha256:{digest}",
        "browser_download_url": "https://downloads.test/installer.exe",
    }
    client = prune.GitHubClient(REPO)
    monkeypatch.setattr(prune.request, "urlopen", lambda req, timeout: Chunks(data))
    actual = client.stream_asset_digests(asset)
    assert actual.size == len(data)
    assert actual.sha256 == digest
    assert actual.sha512 == base64.b64encode(hashlib.sha512(data).digest()).decode()
    with pytest.raises(RuntimeError, match="SHA-256"):
        client.stream_asset_digests({**asset, "digest": "sha256:" + "0" * 64})
    with pytest.raises(RuntimeError, match="size"):
        client.stream_asset_digests({**asset, "size": len(data) - 1})


def test_retained_release_without_recognizable_installer_fails_closed() -> None:
    with pytest.raises(RuntimeError, match="no recognizable NSIS installer"):
        prune.plan_release_cleanup([_release(1, "v9.0.0", [_asset("unexpected.exe", 1)])])


def test_already_renamed_legacy_installer_recovers_missing_metadata() -> None:
    release = _release(3, "v1.4.2", [
        _asset("Nexstep-Setup-1.4.2.exe", 30),
        _asset("Nexstep.Setup.1.4.2.exe.blockmap", 32),
    ])
    uploads, deletions = prune.prepare_metadata_uploads(
        [release], ["v1.4.2"], [], download=lambda asset: prune.AssetDigest(20, "0" * 64, "test-sha512"),
    )
    assert {upload.name for upload in uploads} == {"latest.yml", "SHA256SUMS.txt"}
    assert b"original-installer-bytes" not in next(
        upload.data for upload in uploads if upload.name == "latest.yml"
    )
    assert deletions == []


def _asset(name: str, asset_id: int) -> dict[str, Any]:
    return {"id": asset_id, "name": name, "size": 1234, "browser_download_url": f"https://downloads.test/{name}"}


def _release(
    release_id: int,
    tag: str,
    assets: list[dict[str, Any]],
    *,
    draft: bool = False,
    prerelease: bool = False,
) -> dict[str, Any]:
    return {
        "id": release_id,
        "tag_name": tag,
        "name": tag,
        "body": f"release notes for {tag}",
        "draft": draft,
        "prerelease": prerelease,
        "assets": assets,
    }


class _State:
    def __init__(self, releases: list[dict[str, Any]], missing_asset_ids: set[int]) -> None:
        self.releases = releases
        self.missing_asset_ids = missing_asset_ids
        self.requests: list[tuple[str, str, dict[str, str]]] = []
        self.asset_delete_attempts: list[int] = []
        self.forbidden_mutations: list[tuple[str, str]] = []
        self.auth_headers: list[str | None] = []
        self.lock = threading.RLock()


class _ServerHandle:
    def __init__(self, state: _State, server: ThreadingHTTPServer) -> None:
        self.state = state
        self.server = server
        self.url = f"http://127.0.0.1:{server.server_port}"

    def release(self, tag: str) -> dict[str, Any]:
        with self.state.lock:
            for release in self.state.releases:
                if release["tag_name"] == tag:
                    return release
        raise AssertionError(f"release not found: {tag}")

    def asset_names(self, tag: str) -> set[str]:
        with self.state.lock:
            return {asset["name"] for asset in self.release(tag)["assets"]}


def _make_handler(state: _State) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, payload: Any | None = None) -> None:
            body = b"" if payload is None else json.dumps(payload).encode("utf-8")
            self.send_response(status)
            if payload is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        def do_GET(self) -> None:
            parts = urlsplit(self.path)
            query = {key: values[-1] for key, values in parse_qs(parts.query).items()}
            with state.lock:
                state.requests.append(("GET", parts.path, query))
                state.auth_headers.append(self.headers.get("Authorization"))
            release_assets = re.fullmatch(rf"/repos/{REPO}/releases/(\d+)/assets", parts.path)
            if release_assets:
                with state.lock:
                    release = next(item for item in state.releases if int(item["id"]) == int(release_assets.group(1)))
                    self._send_json(200, release["assets"])
                return
            if parts.path != f"/repos/{REPO}/releases":
                self._send_json(404, {"message": "Not Found"})
                return
            page = int(query.get("page", "1"))
            per_page = int(query.get("per_page", "30"))
            start = (page - 1) * per_page
            with state.lock:
                payload = state.releases[start : start + per_page]
            self._send_json(200, payload)

        def do_DELETE(self) -> None:
            parts = urlsplit(self.path)
            with state.lock:
                state.requests.append(("DELETE", parts.path, {}))
                state.auth_headers.append(self.headers.get("Authorization"))
            prefix = f"/repos/{REPO}/releases/assets/"
            if not parts.path.startswith(prefix):
                with state.lock:
                    state.forbidden_mutations.append(("DELETE", parts.path))
                self._send_json(403, {"message": "Release deletion is not allowed"})
                return
            try:
                asset_id = int(parts.path[len(prefix) :])
            except ValueError:
                self._send_json(404, {"message": "Not Found"})
                return
            with state.lock:
                state.asset_delete_attempts.append(asset_id)
                if asset_id in state.missing_asset_ids:
                    missing = True
                    removed = False
                else:
                    missing = False
                    removed = False
                    for release in state.releases:
                        assets = release.get("assets") or []
                        for index, asset in enumerate(assets):
                            if int(asset["id"]) == asset_id:
                                assets.pop(index)
                                removed = True
                                break
                        if removed:
                            break
            if missing:
                self._send_json(404, {"message": "Not Found"})
            elif removed:
                self._send_json(204)

        def do_PATCH(self) -> None:
            prefix = f"/repos/{REPO}/releases/assets/"
            if not self.path.startswith(prefix):
                self._send_json(403, {"message": "Only asset metadata may be edited"})
                return
            size = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(size) or b"{}")
            asset_id = int(self.path[len(prefix):])
            with state.lock:
                for release in state.releases:
                    for asset in release["assets"]:
                        if int(asset["id"]) == asset_id:
                            asset["name"] = body["name"]
                            self._send_json(200, asset)
                            return
            self._send_json(404, {"message": "Not Found"})

        def do_POST(self) -> None:
            parts = urlsplit(self.path)
            match = re.fullmatch(rf"/repos/{REPO}/releases/(\d+)/assets", parts.path)
            if not match:
                self._send_json(404)
                return
            size = int(self.headers.get("Content-Length", "0"))
            data = self.rfile.read(size)
            name = parse_qs(parts.query).get("name", [""])[0]
            with state.lock:
                release = next(item for item in state.releases if int(item["id"]) == int(match.group(1)))
                release["assets"].append({"id": 100000 + len(release["assets"]), "name": name, "size": len(data)})
            self._send_json(201, {"name": name})

    return Handler


@pytest.fixture
def github_server(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[
    Callable[[list[dict[str, Any]], set[int] | None], _ServerHandle]
]:
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    servers: list[ThreadingHTTPServer] = []

    def start(
        releases: list[dict[str, Any]],
        missing_asset_ids: set[int] | None = None,
    ) -> _ServerHandle:
        state = _State(releases, missing_asset_ids or set())
        server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(state))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        servers.append(server)
        return _ServerHandle(state, server)

    yield start

    for server in servers:
        server.shutdown()
        server.server_close()


def _all_assets(version: str, base_id: int) -> list[dict[str, Any]]:
    return [
        _asset(f"Nexstep-Setup-{version}.exe", base_id),
        _asset(f"Nexstep-{version}.exe", base_id + 1),
        _asset("latest.yml", base_id + 2),
        _asset(f"Nexstep-Setup-{version}.exe.blockmap", base_id + 3),
        _asset("Nexstep-Edge-Extension.zip", base_id + 4),
        _asset("SHA256SUMS.txt", base_id + 5),
    ]


def test_semver_order_keeps_latest_three_and_only_deletes_installer_assets(
    github_server: Callable[..., _ServerHandle],
    capsys: pytest.CaptureFixture[str],
) -> None:
    releases = [
        _release(9, "v1.9.0", _all_assets("1.9.0", 900)),
        _release(11, "v1.10.0", _all_assets("1.10.0", 1100)),
        _release(8, "v1.8.0", _all_assets("1.8.0", 800)),
        _release(7, "v1.7.0", _all_assets("1.7.0", 700)),
        _release(99, "v99.0.0-rc.1", [_asset("Nexstep-99.0.0.exe", 9900)], prerelease=True),
        _release(98, "v99.1.0", [_asset("Nexstep-99.1.0.exe", 9800)], draft=True),
        _release(97, "nightly", [_asset("Nexstep-nightly.exe", 9700)]),
    ]
    handle = github_server(releases)

    exit_code = prune.main(
        ["--repo", REPO, "--api-url", handle.url, "--token", "test-token"]
    )

    assert exit_code == 0
    output = capsys.readouterr().out
    assert "Retained stable releases: v1.10.0, v1.9.0, v1.8.0" in output

    for tag in ("v1.10.0", "v1.9.0", "v1.8.0"):
        version = tag.removeprefix("v")
        assert handle.asset_names(tag) == {
            f"Nexstep-Setup-{version}.exe",
            "latest.yml",
            f"Nexstep-Setup-{version}.exe.blockmap",
            "Nexstep-Edge-Extension.zip",
            "SHA256SUMS.txt",
        }

    # Older stable release remains with its notes, companion ZIP and checksum file,
    # but no Windows installer EXE or stale update metadata remains.
    assert handle.release("v1.7.0")["body"] == "release notes for v1.7.0"
    assert handle.asset_names("v1.7.0") == {"Nexstep-Edge-Extension.zip", "SHA256SUMS.txt"}

    # Draft, prerelease and non-semver releases are never touched.
    assert handle.asset_names("v99.0.0-rc.1") == {"Nexstep-99.0.0.exe"}
    assert handle.asset_names("v99.1.0") == {"Nexstep-99.1.0.exe"}
    assert handle.asset_names("nightly") == {"Nexstep-nightly.exe"}

    # No Release (or Git ref) deletion is ever attempted.
    assert handle.state.forbidden_mutations == []
    assert all(path.startswith(f"/repos/{REPO}/releases/assets/") for _, path, _ in handle.state.requests if _ == "DELETE")
    assert handle.state.auth_headers
    assert all(value == "Bearer test-token" for value in handle.state.auth_headers)


def test_current_tag_never_creates_a_fourth_installer_release(
    github_server: Callable[..., _ServerHandle],
    capsys: pytest.CaptureFixture[str],
) -> None:
    releases = [
        _release(5, "v1.5.0", _all_assets("1.5.0", 500)),
        _release(6, "v1.6.0", _all_assets("1.6.0", 600)),
        _release(9, "v1.9.0", _all_assets("1.9.0", 900)),
        _release(8, "v1.8.0", _all_assets("1.8.0", 800)),
        _release(7, "v1.7.0", _all_assets("1.7.0", 700)),
    ]
    handle = github_server(releases)

    exit_code = prune.main(
        [
            "--repo",
            REPO,
            "--api-url",
            handle.url,
            "--current-tag",
            "v1.6.0",
        ]
    )

    assert exit_code == 0
    assert "Retained stable releases: v1.9.0, v1.8.0, v1.7.0" in capsys.readouterr().out
    assert handle.asset_names("v1.6.0") == {
        "Nexstep-Edge-Extension.zip",
        "SHA256SUMS.txt",
    }
    # The retained v1.7.0 release loses only its non-canonical portable EXE.
    assert handle.asset_names("v1.7.0") == {
        "Nexstep-Setup-1.7.0.exe",
        "latest.yml",
        "Nexstep-Setup-1.7.0.exe.blockmap",
        "Nexstep-Edge-Extension.zip",
        "SHA256SUMS.txt",
    }
    # The older v1.5.0 release remains, but all installer/update assets are removed.
    assert handle.asset_names("v1.5.0") == {"Nexstep-Edge-Extension.zip", "SHA256SUMS.txt"}


def test_dry_run_lists_deletions_without_sending_delete_requests(
    github_server: Callable[..., _ServerHandle],
    capsys: pytest.CaptureFixture[str],
) -> None:
    releases = [
        _release(9, "v1.9.0", _all_assets("1.9.0", 900)),
        _release(8, "v1.8.0", _all_assets("1.8.0", 800)),
        _release(7, "v1.7.0", _all_assets("1.7.0", 700)),
        _release(6, "v1.6.0", _all_assets("1.6.0", 600)),
    ]
    handle = github_server(releases)

    exit_code = prune.main(
        ["--repo", REPO, "--api-url", handle.url, "--dry-run"]
    )

    assert exit_code == 0
    output = capsys.readouterr().out
    assert "[dry-run] would delete v1.9.0/Nexstep-1.9.0.exe" in output
    assert "[dry-run] would delete v1.6.0/Nexstep-Setup-1.6.0.exe" in output
    assert "[dry-run] would delete v1.6.0/latest.yml" in output
    assert handle.state.asset_delete_attempts == []
    assert all(method == "GET" for method, _, _ in handle.state.requests)
    assert len(handle.asset_names("v1.6.0")) == 6


def test_delete_404_is_idempotent_and_does_not_delete_release(
    github_server: Callable[..., _ServerHandle],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(prune.GitHubClient, "stream_asset_digests", lambda self, asset: prune.AssetDigest(20, "0" * 64, "test-sha512"))
    releases = [
        _release(3, "v1.3.0", [_asset("Nexstep-Setup-1.3.0.exe", 31)]),
        _release(2, "v1.2.0", [_asset("Nexstep-Setup-1.2.0.exe", 21)]),
        _release(1, "v1.1.0", [_asset("Nexstep-Setup-1.1.0.exe", 11)]),
        _release(0, "v1.0.0", _all_assets("1.0.0", 100)),
    ]
    # The first installer asset is already absent according to the API.
    handle = github_server(releases, missing_asset_ids={100})

    first_exit = prune.main(["--repo", REPO, "--api-url", handle.url])
    first_output = capsys.readouterr().out
    assert first_exit == 0
    assert "Already absent (404): v1.0.0/Nexstep-Setup-1.0.0.exe" in first_output
    assert "Cleanup complete: 3 asset(s) deleted, 1 absent." in first_output
    assert handle.release("v1.0.0")["body"] == "release notes for v1.0.0"
    # Asset 100 stays in the fake server's stale snapshot because its DELETE returned 404.
    remaining_real_assets = {
        asset["name"]
        for asset in handle.release("v1.0.0")["assets"]
        if int(asset["id"]) != 100
    }
    assert remaining_real_assets == {"Nexstep-Edge-Extension.zip", "SHA256SUMS.txt"}

    # A rerun is also successful and treats already-removed/missing assets as 404.
    second_exit = prune.main(["--repo", REPO, "--api-url", handle.url])
    second_output = capsys.readouterr().out
    assert second_exit == 0
    assert "Already absent (404): v1.0.0/Nexstep-Setup-1.0.0.exe" in second_output
    assert "Cleanup complete: 0 asset(s) deleted, 1 absent." in second_output
    assert handle.state.forbidden_mutations == []


def test_release_pagination_is_followed(
    github_server: Callable[..., _ServerHandle],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(prune.GitHubClient, "stream_asset_digests", lambda self, asset: prune.AssetDigest(20, "0" * 64, "test-sha512"))
    releases = [
        _release(
            version,
            f"v1.{version}.0",
            [_asset(f"Nexstep-Setup-1.{version}.0.exe", 10_000 + version)],
        )
        for version in range(100, -1, -1)
    ]
    assert len(releases) == 101
    handle = github_server(releases)

    exit_code = prune.main(
        ["--repo", REPO, "--api-url", handle.url, "--dry-run"]
    )

    assert exit_code == 0
    output = capsys.readouterr().out
    get_pages = [
        query.get("page")
        for method, path, query in handle.state.requests
        if method == "GET" and path == f"/repos/{REPO}/releases"
    ]
    assert get_pages == ["1", "2"]
    assert all(
        query.get("per_page") == "100"
        for method, _, query in handle.state.requests
        if method == "GET"
    )
    assert "Retained stable releases: v1.100.0, v1.99.0, v1.98.0" in output
    assert "[dry-run] would delete v1.0.0/Nexstep-Setup-1.0.0.exe" in output
    assert handle.state.asset_delete_attempts == []


def test_tag_and_update_metadata_matchers() -> None:
    assert prune.parse_stable_version("v1.10.0") == (1, 10, 0)
    assert prune.parse_stable_version("v1.10.0") > prune.parse_stable_version("v1.9.0")
    assert prune.parse_stable_version("v1.2.3-beta.1") is None
    assert prune.parse_stable_version("release-1.2.3") is None
    assert prune.canonical_installer_name("v1.10.0") == "Nexstep-Setup-1.10.0.exe"
    for name in (
        "latest.yml",
        "latest.yaml",
        "latest-linux.yml",
        "latest-mac.yml",
        "Nexstep-Setup-1.4.2.exe.blockmap",
    ):
        assert prune.is_update_metadata_asset(name), name
    for name in ("Nexstep-Edge-Extension.zip", "SHA256SUMS.txt", "notes.md"):
        assert not prune.is_update_metadata_asset(name), name


def test_legacy_nsis_is_renamed_and_metadata_hashes_actual_bytes(
    github_server: Callable[..., _ServerHandle],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    legacy = [
        _release(3, "v1.3.0", [
            _asset("Nexstep.Setup.1.3.0.exe", 30),
            _asset("Nexstep.1.3.0.exe", 31),
            _asset("Nexstep.Setup.1.3.0.exe.blockmap", 32),
            _asset("SHA256SUMS.txt", 33),
        ]),
    ]
    handle = github_server(legacy)
    monkeypatch.setattr(prune.GitHubClient, "stream_asset_digests", lambda self, asset: prune.AssetDigest(20, "0" * 64, "test-sha512"))
    uploads: list[prune.AssetUpload] = []
    monkeypatch.setattr(prune.GitHubClient, "upload_asset", lambda self, upload, replace=False: uploads.append(upload))
    assert prune.main(["--repo", REPO, "--api-url", handle.url]) == 0
    assert "Nexstep-Setup-1.3.0.exe" in handle.asset_names("v1.3.0")
    assert "Nexstep.1.3.0.exe" not in handle.asset_names("v1.3.0")
    latest = next(upload for upload in uploads if upload.name == "latest.yml")
    import yaml
    parsed = yaml.safe_load(latest.data)
    assert parsed["path"] == "Nexstep-Setup-1.3.0.exe"
    assert parsed["files"][0]["size"] == 20
    assert parsed["sha512"] == "test-sha512"
    checksum = next(upload for upload in uploads if upload.name == "SHA256SUMS.txt")
    assert "0" * 64 in checksum.data.decode()
    assert "Nexstep.Setup.1.3.0.exe.blockmap" not in handle.asset_names("v1.3.0")
    assert handle.state.asset_delete_attempts.count(33) == 0  # upload is mocked in this case
    assert "Renamed v1.3.0/Nexstep.Setup.1.3.0.exe" in capsys.readouterr().out
