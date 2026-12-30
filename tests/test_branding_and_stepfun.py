"""User-facing branding and StepFun onboarding, isolated from real user config."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from job_agent.brand import APP_NAME, EMAIL_SUBJECT_PREFIX
from job_agent.config import LLMConfig, UserConfig
from job_agent.db import Database
from job_agent.llm.openai_compat import OpenAICompatibleProvider, build_llm_provider
from job_agent.presets import resolve_llm_preset
from job_agent.settings_store import read_safe_app_settings, save_app_settings
from job_agent.stage3.review_server import create_review_app
from job_agent.stage3.workbench_ui import REVIEW_HTML


@pytest.fixture(autouse=True)
def isolate_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JOB_AUTO_ROOT", str(tmp_path))
    monkeypatch.setenv("JOB_AUTO_CODE_ROOT", str(Path(__file__).resolve().parents[1]))


def test_stepfun_preset_and_local_key_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    preset = resolve_llm_preset("stepfun")
    assert preset["base_url"] == "https://api.stepfun.com/v1"
    assert preset["api_key_env"] == "STEPFUN_API_KEY"
    assert preset["default_model"] == ""
    assert preset["recommended_model"] == "step-3.5-flash"
    assert preset["signup_url"] == "https://platform.stepfun.com/interface-key"
    assert "sk-" in preset["key_placeholder"]
    monkeypatch.setenv("STEPFUN_API_KEY", "sk-test-only-secret")
    provider = build_llm_provider(UserConfig(llm=LLMConfig(primary_provider="stepfun", api_key_env="STEPFUN_API_KEY", default_model="step-3.5-flash")), project_root=tmp_path)
    assert isinstance(provider, OpenAICompatibleProvider)
    assert provider._resolve_api_key() == "sk-test-only-secret"
    save_app_settings({"llm": {"primary_provider": "stepfun", "default_model": "step-3.5-flash", "api_key": "sk-test-only-secret"}}, root=tmp_path)
    assert "STEPFUN_API_KEY=sk-test-only-secret" in (tmp_path / ".env").read_text(encoding="utf-8")
    safe = read_safe_app_settings(root=tmp_path)
    assert safe["llm"]["primary_provider"] == "stepfun"
    assert safe["llm"]["api_key_masked"] != "sk-test-only-secret"
    # Existing Zhipu configurations remain resolvable, without free-model claims.
    zhipu = resolve_llm_preset("zhipu")
    assert zhipu["base_url"].startswith("https://open.bigmodel.cn/")
    assert "免费" not in zhipu["label"] and "免费" not in zhipu["hint"]


def test_test_email_and_notification_use_nexstep(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db = Database(tmp_path / "brand.db")
    db.init_schema()
    app = create_review_app(db_path=db.db_path, output_root=tmp_path / "output")
    sent: dict[str, Any] = {}
    def fake_email(cfg: object, **kwargs: Any) -> dict[str, Any]:
        sent.update(kwargs)
        return {"status": "ok"}
    monkeypatch.setattr("job_agent.stage3.digest.send_email_digest", fake_email)
    monkeypatch.setattr("job_agent.stage3.routers.system_relay.load_user_config", lambda: UserConfig())
    with TestClient(app) as client:
        email = client.post("/api/system/test-email")
        assert email.status_code == 200
        assert sent["subject"] == f"{EMAIL_SUBJECT_PREFIX} 邮箱连通测试邮件"
        for value in sent.values():
            if isinstance(value, str):
                assert "Job-auto" not in value
        pushed = client.post("/api/notifications/test")
        assert pushed.status_code == 200
    rows = db.list_notifications(limit=10)
    assert any(APP_NAME in row["title"] for row in rows)
    assert all("Job-auto" not in row["title"] for row in rows)


def test_legacy_visible_brand_preserves_protocol_keys() -> None:
    assert "<title>Nexstep" in REVIEW_HTML or "<title>下一站 · Nexstep" in REVIEW_HTML
    assert "欢迎使用 下一站 · Nexstep" in REVIEW_HTML
    assert "欢迎使用 Job-auto" not in REVIEW_HTML
    # The server injects legacy API tokens; this static template must not rename them.
    security_source = (Path(__file__).resolve().parents[1] / "src" / "job_agent" / "http_security.py").read_text(encoding="utf-8")
    assert "X-JobAuto-Token" in security_source
    assert "job-auto-token" in security_source
