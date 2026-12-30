"""Release cleanup aborts before installer deletion on metadata failures."""

from __future__ import annotations

from test_release_cleanup import _asset, _release, prune


def test_upload_failure_does_not_continue_to_installer_cleanup(monkeypatch) -> None:
    releases = [_release(1, "v1.4.2", [_asset("Nexstep.Setup.1.4.2.exe", 1), _asset("Nexstep.1.4.2.exe", 2)])]
    monkeypatch.setattr(prune.GitHubClient, "list_releases", lambda self: releases)
    monkeypatch.setattr(prune.GitHubClient, "stream_asset_digests", lambda self, asset: prune.AssetDigest(20, "0" * 64, "test-sha512"))
    monkeypatch.setattr(prune.GitHubClient, "rename_asset", lambda self, rename: None)
    def fail_upload(upload, *, replace: bool = False) -> None:
        raise RuntimeError("simulated upload failure")
    monkeypatch.setattr(prune.GitHubClient, "upload_asset", fail_upload)
    deleted: list[int] = []
    monkeypatch.setattr(prune.GitHubClient, "delete_asset", lambda self, asset_id: deleted.append(asset_id))
    assert prune.main(["--repo", "LINK01LI/Nexstep", "--api-url", "http://unused"]) == 1
    assert deleted == []
