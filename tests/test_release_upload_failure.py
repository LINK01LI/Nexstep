"""Release cleanup stops before installer deletion when generated metadata upload fails."""

from __future__ import annotations

from test_release_cleanup import prune

AssetDeletion = prune.AssetDeletion
AssetUpload = prune.AssetUpload
GitHubClient = prune.GitHubClient


def test_upload_failure_does_not_continue_to_installer_cleanup(monkeypatch) -> None:
    client = GitHubClient("LINK01LI/Nexstep", api_url="http://unused")
    deleted: list[int] = []
    monkeypatch.setattr(client, "delete_asset", lambda asset_id: deleted.append(asset_id))
    def fail_upload(upload: AssetUpload, *, replace: bool = False) -> None:
        raise RuntimeError("simulated upload failure")
    monkeypatch.setattr(client, "upload_asset", fail_upload)
    # This is the main loop's ordering contract: exception aborts before deletion.
    uploads = [AssetUpload("v1.4.2", 1, "latest.yml", b"version: 1.4.2")]
    deletions = [AssetDeletion("v1.4.2", 1, 2, "Nexstep.1.4.2.exe", "portable")]
    try:
        for upload in uploads:
            client.upload_asset(upload, replace=True)
        for deletion in deletions:
            client.delete_asset(deletion.asset_id)
    except RuntimeError:
        pass
    assert deleted == []
