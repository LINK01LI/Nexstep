"""Offline lifecycle tests for NCSS offline detection, status gating, and pagination."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from job_agent.cloud_relay import pull_and_apply_relay_actions, push_packages_to_relay, seal_payload
from job_agent.config import CloudRelayConfig, UserConfig
from job_agent.db import Database
from job_agent.master import MasterEducation, MasterProfile, QABank
from job_agent.sources import ncss as ncss_mod
from job_agent.sources.ncss import NcssPublicAdapter
from job_agent.stage3.digest import build_daily_digest
from job_agent.stage4.delivery import (
    fetch_ncss_job_detail,
    parse_ncss_detail_html,
    prepare_delivery_bundles,
    recheck_ncss_active_jobs,
    recheck_ncss_job,
)
from job_agent.stage5.daily_cycle import run_daily_cycle, tailor_single_job


@pytest.fixture(autouse=True)
def _isolate_job_auto_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JOB_AUTO_ROOT", str(tmp_path))


OFFLINE_HTML = '<div class="jobdetail-box"><div class=fr>职位已下线</div></div>'
ACTIVE_HTML = (
    '<div class="jobdetail-box"><div class="mainContent mainContent-geshi">'
    '工作地点：杭州；请通过 https://campus.demo.com/apply 投递或联系 hr@demo.com'
    "</div></div>"
)


def _job_dict(
    *,
    source: str = "ncss",
    key: str = "1",
    company: str | None = None,
    title: str = "财务管培生",
    status: str = "active",
    url: str | None = None,
    jd_text: str = "财务 核算",
) -> dict[str, Any]:
    return {
        "source": source,
        "source_job_id": key,
        "company": company or f"示例企业{key}",
        "title": title,
        "cities": ["杭州"],
        "job_type": "校招",
        "jd_text": jd_text,
        "url": url or f"https://www.ncss.cn/student/jobs/{key}/detail.html",
        "apply_channel": "company_portal",
        "apply_target": url or f"https://www.ncss.cn/student/jobs/{key}/detail.html",
        "deadline": "",
        "industry": "",
        "status": status,
        "dedup_hash": f"hash-{source}-{key}",
        "priority_rank": 20,
    }


def _seed_job(db: Database, **kwargs: Any) -> int:
    db.upsert_jobs([_job_dict(**kwargs)])
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id FROM jobs WHERE dedup_hash = ?",
            (f"hash-{kwargs.get('source', 'ncss')}-{kwargs.get('key', '1')}",),
        ).fetchone()
        return int(row["id"])


def _seed_package(db: Database, master_id: int, job_id: int, score: int = 90) -> int:
    match_id = db.insert_match(
        job_id=job_id,
        master_version_id=master_id,
        rule_pass=True,
        score=score,
        reasons=[],
        gaps=[],
        strategy={},
        model="test",
        prompt_version="v1",
    )
    return db.insert_package(
        job_id=job_id,
        match_id=match_id,
        master_version_id=master_id,
        resume_pdf_path="",
        diff_md_path="",
        qa={},
        greeting="您好",
        retry_count=0,
        factcheck_status="pass",
    )


def test_parse_ncss_detail_html_detects_only_exact_offline_badge() -> None:
    parsed = parse_ncss_detail_html(OFFLINE_HTML)
    assert parsed["detail_text"] == ""
    assert parsed["offline"] is True
    assert parsed["is_offline"] is True
    assert parsed["status"] == "expired"
    assert parsed["status_reason"] == "职位已下线"

    quoted = parse_ncss_detail_html('<div class="status fr">职位已下线</div>')
    assert quoted["offline"] is True

    for html_text in (
        '<div class="fr">职位已下线（其他）</div>',
        '<div class="other">职位已下线</div>',
        '<div class="fr">该职位已下线</div>',
        '<p>职位已下线</p>',
        '<div class="fr"> </div>',
        "",
    ):
        sample = parse_ncss_detail_html(html_text)
        assert sample["offline"] is False
        assert sample["status"] == "unknown"
        assert sample["status_reason"] == ""


def test_fetch_ncss_detail_only_marks_explicit_badge_not_http_or_unknown() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "offline" in str(request.url):
            return httpx.Response(200, text=OFFLINE_HTML)
        if "active" in str(request.url):
            return httpx.Response(200, text=ACTIVE_HTML)
        if "http500" in str(request.url):
            return httpx.Response(500, text=OFFLINE_HTML)
        if "unknown" in str(request.url):
            return httpx.Response(200, text="<html><body>请稍后再试</body></html>")
        raise httpx.ConnectError("offline", request=request)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        offline = fetch_ncss_job_detail(
            "https://www.ncss.cn/student/jobs/offline/detail.html", client=client
        )
        active = fetch_ncss_job_detail(
            "https://www.ncss.cn/student/jobs/active/detail.html", client=client
        )
        http500 = fetch_ncss_job_detail(
            "https://www.ncss.cn/student/jobs/http500/detail.html", client=client
        )
        unknown = fetch_ncss_job_detail(
            "https://www.ncss.cn/student/jobs/unknown/detail.html", client=client
        )
        network = fetch_ncss_job_detail(
            "https://www.ncss.cn/student/jobs/network/detail.html", client=client
        )

    assert offline["ok"] is True and offline["offline"] is True
    assert active["ok"] is True and active["offline"] is False
    assert active["status"] == "unknown"
    assert http500["ok"] is False and http500["offline"] is False
    assert unknown["ok"] is True and unknown["offline"] is False
    assert network["ok"] is False and network["offline"] is False


def test_recheck_ncss_active_jobs_marks_only_confirmed_offline(tmp_path: Path) -> None:
    db = Database(tmp_path / "lifecycle.db")
    db.init_schema()
    offline_id = _seed_job(db, key="offline")
    active_id = _seed_job(db, key="active")
    err_id = _seed_job(db, key="http500")
    unknown_id = _seed_job(db, key="unknown")
    other_id = _seed_job(db, source="zhaopin", key="other", url="https://example.com/other")

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/offline/" in url:
            return httpx.Response(200, text=OFFLINE_HTML)
        if "/active/" in url:
            return httpx.Response(200, text=ACTIVE_HTML)
        if "/http500/" in url:
            return httpx.Response(502, text=OFFLINE_HTML)
        if "/unknown/" in url:
            return httpx.Response(200, text="<html><body>验证码</body></html>")
        raise AssertionError(f"unexpected request: {url}")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        res = recheck_ncss_active_jobs(
            db,
            limit=10,
            min_interval_hours=0,
            client=client,
            request_interval=0,
        )

    assert res["marked_expired"] == 1
    assert res["expired_job_ids"] == [offline_id]
    assert res["verified_active"] == 1
    assert res["unknown"] == 1
    assert len(res["errors"]) == 1
    assert res["checked"] == 4

    with db.connect() as conn:
        rows = {int(r["id"]): dict(r) for r in conn.execute("SELECT * FROM jobs").fetchall()}
    offline = rows[offline_id]
    assert offline["status"] == "expired"
    assert offline["status_reason"] == "职位已下线"
    assert offline["status_checked_at"]
    assert offline["status_changed_at"]
    assert rows[active_id]["status"] == "active"
    assert rows[active_id]["status_checked_at"]
    assert rows[err_id]["status"] == "active"
    assert rows[err_id]["status_checked_at"] == ""
    assert rows[unknown_id]["status"] == "active"
    assert rows[unknown_id]["status_checked_at"] == ""
    assert rows[other_id]["status"] == "active"

    events = db.list_job_status_events(job_id=offline_id)
    assert len(events) == 1
    assert events[0]["from_status"] == "active"
    assert events[0]["to_status"] == "expired"
    assert events[0]["reason"] == "职位已下线"
    assert events[0]["source"] == "ncss"

    # Recently checked verified-active jobs are skipped when the low-frequency interval is on.
    future = datetime.now(tz=UTC) + timedelta(hours=1)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        second = recheck_ncss_active_jobs(
            db,
            limit=10,
            min_interval_hours=24,
            client=client,
            request_interval=0,
            now=future,
        )
    assert second["skipped_recent"] >= 1
    assert active_id not in second["expired_job_ids"]


def test_upsert_status_transitions_and_no_unverified_revival(tmp_path: Path) -> None:
    db = Database(tmp_path / "upsert.db")
    db.init_schema()
    job = _job_dict(source="ncss", key="upsert")
    db.upsert_jobs([job])
    with db.connect() as conn:
        jid = int(conn.execute("SELECT id FROM jobs").fetchone()["id"])

    confirmed = {
        **job,
        "status": "expired",
        "status_reason": "职位已下线",
        "status_checked_at": "2026-12-30T10:00:00+00:00",
    }
    res = db.upsert_jobs([confirmed])
    assert res["updated"] == 1
    with db.connect() as conn:
        row = dict(conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone())
    assert row["status"] == "expired"
    assert row["status_reason"] == "职位已下线"
    assert row["status_checked_at"] == "2026-12-30T10:00:00+00:00"
    assert row["status_changed_at"]
    assert len(db.list_job_status_events(job_id=jid)) == 1

    # A later unverified active listing must never revive an expired job.
    stale_active = {**job, "status": "active", "status_checked_at": "2026-12-31T10:00:00+00:00"}
    db.upsert_jobs([stale_active])
    with db.connect() as conn:
        row = dict(conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone())
    assert row["status"] == "expired"
    assert row["status_reason"] == "职位已下线"
    assert len(db.list_job_status_events(job_id=jid)) == 1

    # Confirmed offline from another source must not overwrite this source row.
    active_job = _job_dict(source="ncss", key="other-source")
    db.upsert_jobs([active_job])
    db.upsert_jobs([{**active_job, "source": "zhaopin", "status": "expired"}])
    with db.connect() as conn:
        other_row = dict(
            conn.execute("SELECT * FROM jobs WHERE dedup_hash = ?", (active_job["dedup_hash"],)).fetchone()
        )
    assert other_row["status"] == "active"

    # filtered_out is also terminal for unverified active upserts.
    filtered = _job_dict(source="ncss", key="filtered", status="filtered_out")
    db.upsert_jobs([filtered])
    db.upsert_jobs([{**filtered, "status": "active"}])
    with db.connect() as conn:
        filtered_row = dict(
            conn.execute("SELECT * FROM jobs WHERE dedup_hash = ?", (filtered["dedup_hash"],)).fetchone()
        )
    assert filtered_row["status"] == "filtered_out"


def test_expired_jobs_block_packaging_review_approval_digest_relay_and_delivery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = Database(tmp_path / "gating.db")
    db.init_schema()
    master_id = db.upsert_master_version(version_tag="v1", profile_json="{}", qa_bank_json="{}")

    expired_pkg_job = _seed_job(db, key="pkg-expired")
    expired_pkg = _seed_package(db, master_id, expired_pkg_job)
    db.mark_job_expired(expired_pkg_job, reason="职位已下线", source="ncss")

    expired_match_job = _seed_job(db, key="match-expired")
    db.insert_match(
        job_id=expired_match_job,
        master_version_id=master_id,
        rule_pass=True,
        score=95,
        reasons=[],
        gaps=[],
        strategy={},
        model="test",
        prompt_version="v1",
    )
    db.mark_job_expired(expired_match_job, reason="职位已下线", source="ncss")

    active_pkg_job = _seed_job(db, key="pkg-active")
    active_pkg = _seed_package(db, master_id, active_pkg_job)

    pending_default = db.list_packages_for_review(decision_filter="pending", min_score=0)
    assert [item["package_id"] for item in pending_default] == [active_pkg]
    inactive_pkgs = db.list_packages_for_review(
        decision_filter="all", min_score=0, include_inactive=True
    )
    assert {p["package_id"] for p in inactive_pkgs} == {expired_pkg, active_pkg}
    assert db.get_matches_needing_packages(master_version_id=master_id, min_score=0) == []
    pending_all = db.get_matches_needing_packages(
        master_version_id=master_id, min_score=0, include_inactive=True
    )
    assert {job["id"] for job, _ in pending_all} == {expired_match_job}

    with pytest.raises(ValueError, match="禁止审批通过"):
        db.record_decision(package_id=expired_pkg, decision="approve")
    with db.connect() as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM decisions WHERE package_id = ?", (expired_pkg,)
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM applications WHERE package_id = ?", (expired_pkg,)
        ).fetchone()[0] == 0

    with db.connect() as conn:
        current_match = conn.execute(
            "SELECT id FROM matches WHERE job_id = ?", (expired_match_job,)
        ).fetchone()["id"]
    with pytest.raises(ValueError, match="禁止生成新投递包"):
        db.insert_package(
            job_id=expired_match_job,
            match_id=int(current_match),
            master_version_id=master_id,
            resume_pdf_path="",
            diff_md_path="",
            qa={},
            greeting="",
            retry_count=0,
            factcheck_status="pass",
        )

    # Historical approved application stays in DB but default queries skip it.
    app_res = db.record_decision(package_id=active_pkg, decision="approve")
    app_id = int(app_res["application_id"])
    db.mark_job_expired(active_pkg_job, reason="职位已下线", source="ncss")
    assert db.list_applications() == []
    retained = db.list_applications(include_inactive=True)
    assert [int(a["id"]) for a in retained] == [app_id]
    assert retained[0]["job_status"] == "expired"
    assert retained[0]["status_reason"] == "职位已下线"

    out_root = tmp_path / "output"
    prep = prepare_delivery_bundles(db, output_root=out_root, enrich_ncss=False)
    assert prep["prepared_count"] == 0
    assert prep["staged_pdfs"] == []
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM applications WHERE id = ?", (app_id,)).fetchone()[0] == 1

    digest = build_daily_digest(db, output_dir=out_root / "digest", min_score=0, top_n=20)
    assert digest["packages_count"] == 0
    assert digest["applications_count"] == 0
    inactive_digest = build_daily_digest(
        db, output_dir=out_root / "digest_inactive", min_score=0, top_n=20, include_inactive=True
    )
    assert inactive_digest["packages_count"] == 2
    assert inactive_digest["applications_count"] == 1

    # Relay defaults to active packages; explicit include_inactive can see history.
    monkeypatch.setenv("CLOUD_RELAY_SECRET", "offline-test-secret-01")
    relay_cfg = UserConfig(
        cloud_relay=CloudRelayConfig(
            enabled=True,
            provider="none",
            endpoint_url="",
            pairing_id="pair-offline-test",
        )
    )
    pushed_active = push_packages_to_relay(db, relay_cfg, project_root=tmp_path)
    assert pushed_active["status"] == "ok"
    assert pushed_active["pushed_count"] == 0
    pushed_all = push_packages_to_relay(
        db,
        relay_cfg,
        project_root=tmp_path,
        decision_filter="all",
        include_inactive=True,
    )
    assert pushed_all["status"] == "ok"
    assert pushed_all["pushed_count"] == 2


def test_expired_history_status_gate_and_mobile_batch_continue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = Database(tmp_path / "history-gate.db")
    db.init_schema()
    master_id = db.upsert_master_version(version_tag="v1", profile_json="{}", qa_bank_json="{}")
    expired_job = _seed_job(db, key="expired-history")
    active_job = _seed_job(db, key="active-history")
    expired_pkg = _seed_package(db, master_id, expired_job)
    active_pkg = _seed_package(db, master_id, active_job)
    app_id = int(db.record_decision(package_id=expired_pkg, decision="approve")["application_id"])
    db.mark_job_expired(expired_job, reason="职位已下线", source="ncss")
    with pytest.raises(ValueError, match="不可推进"):
        db.update_application_status(application_id=app_id, status="已投递")
    assert db.update_application_status(application_id=app_id, status="已归档")["status"] == "已归档"
    monkeypatch.setenv("CLOUD_RELAY_SECRET", "mobile-batch-test-secret")
    cfg = UserConfig(cloud_relay=CloudRelayConfig(enabled=True, provider="none", pairing_id="mobile-batch-test"))
    envelope = seal_payload({"actions": [
        {"package_id": expired_pkg, "decision": "approve"},
        {"package_id": active_pkg, "decision": "approve"},
    ]}, "mobile-batch-test-secret", pairing_id="mobile-batch-test")
    from job_agent.cloud_relay import LocalLoopbackRelayStub
    LocalLoopbackRelayStub(tmp_path / "local" / "relay_stub").ack_actions(envelope)
    result = pull_and_apply_relay_actions(db, cfg, project_root=tmp_path)
    assert result["applied_count"] == 1
    assert result["applied"][0]["package_id"] == active_pkg
    assert any(item["reason"] == "job_inactive" and item["package_id"] == expired_pkg for item in result["skipped"])


def test_delivery_prep_detects_ncss_offline_during_enrichment(tmp_path: Path) -> None:
    db = Database(tmp_path / "prep-offline.db")
    db.init_schema()
    master_id = db.upsert_master_version(version_tag="v1", profile_json="{}", qa_bank_json="{}")
    job_id = _seed_job(db, key="prep-offline")
    pkg_id = _seed_package(db, master_id, job_id)
    dec = db.record_decision(package_id=pkg_id, decision="approve")
    app_id = int(dec["application_id"])

    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=OFFLINE_HTML))
    with httpx.Client(transport=transport) as client:
        prep = prepare_delivery_bundles(
            db, output_root=tmp_path / "out", enrich_ncss=True, client=client
        )
    assert prep["prepared_count"] == 0
    assert prep["staged_pdfs"] == []
    with db.connect() as conn:
        job_row = conn.execute("SELECT status, status_reason FROM jobs WHERE id = ?", (job_id,)).fetchone()
        app_count = conn.execute("SELECT COUNT(*) FROM applications WHERE id = ?", (app_id,)).fetchone()[0]
    assert job_row["status"] == "expired"
    assert job_row["status_reason"] == "职位已下线"
    assert app_count == 1


def test_ncss_adapter_offset_is_page_minus_one_times_page_size(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    offsets: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params["offset"])
        offsets.append(offset)
        if offset == 0:
            items = [
                {"jobId": "n1", "jobName": "财务岗一", "recName": "甲公司", "areaCodeName": "北京"},
                {"jobId": "n2", "jobName": "财务岗二", "recName": "乙公司", "areaCodeName": "北京"},
            ]
        elif offset == 2:
            items = [
                {"jobId": "n3", "jobName": "财务岗三", "recName": "丙公司", "areaCodeName": "北京"},
            ]
        else:
            return httpx.Response(500, text="unexpected offset")
        return httpx.Response(200, json={"data": {"list": items}})

    transport = httpx.MockTransport(handler)
    original_client = ncss_mod.httpx.Client

    def _client_factory(*args: Any, **kwargs: Any) -> httpx.Client:
        kwargs.pop("transport", None)
        return original_client(*args, transport=transport, **kwargs)

    monkeypatch.setattr(ncss_mod.httpx, "Client", _client_factory)
    adapter = NcssPublicAdapter(
        area_codes=[("110000", "北京")],
        keywords=["财务"],
        max_pages=2,
        page_size=2,
        request_interval=0,
    )
    jobs = list(adapter.fetch_jobs())
    assert [j["source_job_id"] for j in jobs] == ["n1", "n2", "n3"]
    assert offsets == [0, 2]


def test_daily_cycle_runs_ncss_recheck_even_without_source_sync(
    tmp_path: Path,
) -> None:
    db = Database(tmp_path / "daily.db")
    db.init_schema()
    db.upsert_master_version(version_tag="v1", profile_json="{}", qa_bank_json="{}")
    job_id = _seed_job(db, key="daily-offline")
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=OFFLINE_HTML))
    with httpx.Client(transport=transport) as client:
        res = run_daily_cycle(
            db,
            cfg=UserConfig(),
            output_root=tmp_path / "out",
            sync_sources=False,
            sync_edge=False,
            run_prefilter=False,
            run_llm=False,
            send_email=False,
            sync_relay=False,
            refresh_progress=False,
            ncss_client=client,
            ncss_recheck_min_interval_hours=0,
        )
    assert res["status"] == "ok"
    assert res["steps"]["sync"] == {"skipped": True}
    assert res["steps"]["ncss_recheck"]["marked_expired"] == 1
    with db.connect() as conn:
        row = conn.execute("SELECT status, status_reason FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert row["status"] == "expired"
    assert row["status_reason"] == "职位已下线"


def test_selected_ncss_candidate_is_rechecked_even_after_maintenance(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = Database(tmp_path / "selected-candidate.db")
    db.init_schema()
    profile = MasterProfile(version_tag="v1", education=MasterEducation(school="脱敏示例大学", major="会计学", degree="本科", period="2023-2027", graduation_year=2027))
    master_id = db.upsert_master_version(version_tag="v1", profile_json=profile.model_dump_json(), qa_bank_json=QABank(version_tag="v1").model_dump_json())
    job_id = _seed_job(db, key="selected-offline")
    db.insert_match(job_id=job_id, master_version_id=master_id, rule_pass=True, score=95, reasons=[], gaps=[], strategy={}, model="test", prompt_version="v1")
    checked: list[int] = []
    def fake_recheck(db_arg: Database, job_id_arg: int, *, client: httpx.Client | None = None) -> dict[str, Any]:
        checked.append(job_id_arg)
        db_arg.mark_job_expired(job_id_arg, reason="职位已下线", source="ncss")
        return {"status": "expired", "reason": "职位已下线"}
    monkeypatch.setattr("job_agent.stage5.daily_cycle.recheck_ncss_active_jobs", lambda *args, **kwargs: {"skipped": True})
    monkeypatch.setattr("job_agent.stage5.daily_cycle.recheck_ncss_job", fake_recheck)
    def fail_if_llm_called(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("offline candidate must not reach LLM tailoring")
    monkeypatch.setattr("job_agent.stage5.daily_cycle.build_package_for_match", fail_if_llm_called)
    result = run_daily_cycle(db, cfg=UserConfig(), output_root=tmp_path / "out", sync_sources=False, sync_edge=False, run_prefilter=False, run_llm=True, package_limit=5, sync_relay=False, refresh_progress=False)
    assert checked == [job_id]
    assert result["steps"]["stage2"]["packages_built"] == 0
    assert db.list_packages_for_review() == []


def test_single_job_tailor_rechecks_ncss_before_packaging(tmp_path: Path) -> None:
    db = Database(tmp_path / "single.db")
    db.init_schema()
    job_id = _seed_job(db, key="single-offline")
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=OFFLINE_HTML))
    with (
        httpx.Client(transport=transport) as client,
        pytest.raises(ValueError, match="禁止生成新投递包"),
    ):
        tailor_single_job(
            db,
            UserConfig(),
            job_id=job_id,
            output_root=tmp_path / "out",
            prompts_root=tmp_path / "prompts",
            root=tmp_path,
            ncss_client=client,
        )
    with db.connect() as conn:
        row = conn.execute("SELECT status, status_reason FROM jobs WHERE id = ?", (job_id,)).fetchone()
        assert conn.execute("SELECT COUNT(*) FROM packages").fetchone()[0] == 0
    assert row["status"] == "expired"
    assert row["status_reason"] == "职位已下线"


def test_single_job_tailor_does_not_misjudge_ncss_http_error(tmp_path: Path) -> None:
    db = Database(tmp_path / "single-http-error.db")
    db.init_schema()
    job_id = _seed_job(db, key="single-http-error")
    transport = httpx.MockTransport(lambda request: httpx.Response(503, text=OFFLINE_HTML))
    # HTTP failure must not mark the job offline; it proceeds until the missing master check.
    with (
        httpx.Client(transport=transport) as client,
        pytest.raises(ValueError, match="尚未导入个人简历母版"),
    ):
        tailor_single_job(
            db,
            UserConfig(),
            job_id=job_id,
            output_root=tmp_path / "out",
            prompts_root=tmp_path / "prompts",
            root=tmp_path,
            ncss_client=client,
        )
    with db.connect() as conn:
        row = conn.execute("SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
    assert row["status"] == "active"
    with httpx.Client(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, text=OFFLINE_HTML))
    ) as offline_client:
        direct = recheck_ncss_job(db, job_id, client=offline_client)
    assert direct["status"] == "expired"
