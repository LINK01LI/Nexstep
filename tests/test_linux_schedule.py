from __future__ import annotations

import subprocess
import sys
from pathlib import Path, PurePosixPath

import pytest

from job_agent import linux_schedule as ls
from job_agent import settings_store


class FakeSystemctl:
    """In-memory systemctl --user double; never invokes the host user manager."""

    def __init__(
        self,
        *,
        bus_error: str | None = None,
        enabled_state: str = "disabled",
        active_state: str = "inactive",
        next_run: str = "",
        installed: bool = False,
        show_error: str | None = None,
    ) -> None:
        self.calls: list[list[str]] = []
        self.bus_error = bus_error
        self.enabled_state = enabled_state
        self.active_state = active_state
        self.next_run = next_run
        self.installed = installed
        self.show_error = show_error

    @staticmethod
    def _result(
        command: list[str], rc: int = 0, stdout: str = "", stderr: str = ""
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, rc, stdout, stderr)

    def __call__(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(list(command))
        if self.bus_error:
            return self._result(command, 1, "", self.bus_error)
        args = list(command[2:])
        verb = args[0] if args else ""
        if verb == "daemon-reload":
            return self._result(command)
        if verb == "enable":
            self.installed = True
            self.enabled_state = "enabled"
            self.active_state = "active"
            self.next_run = self.next_run or "Fri 2027-01-01 07:35:00 CST"
            return self._result(command)
        if verb == "disable":
            if not self.installed:
                return self._result(
                    command,
                    1,
                    "",
                    f"Failed to disable unit: Unit file {ls.TIMER_NAME} does not exist.",
                )
            self.installed = False
            self.enabled_state = "not-found"
            self.active_state = "inactive"
            self.next_run = ""
            return self._result(command)
        if verb == "is-enabled":
            rc = 0 if self.enabled_state in {"enabled", "enabled-runtime"} else 4
            return self._result(command, rc, self.enabled_state + "\n")
        if verb == "is-active":
            rc = 0 if self.active_state == "active" else 4
            return self._result(command, rc, self.active_state + "\n")
        if verb == "show":
            if self.show_error:
                return self._result(command, 1, "", self.show_error)
            return self._result(command, 0, (self.next_run + "\n") if self.next_run else "")
        return self._result(command, 1, "", f"unexpected systemctl call: {command}")


@pytest.fixture(autouse=True)
def _isolated_home_and_xdg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    home = tmp_path / "isolated-home"
    xdg = tmp_path / "isolated-xdg-config"
    home.mkdir()
    xdg.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    ls._clear_cache()
    yield
    ls._clear_cache()


def test_resolve_unit_dir_honors_xdg_and_home_fallback(tmp_path: Path) -> None:
    xdg = tmp_path / "custom-xdg"
    assert ls.resolve_unit_dir(
        {"HOME": str(tmp_path / "home"), "XDG_CONFIG_HOME": str(xdg)}
    ) == xdg / "systemd" / "user"

    home = tmp_path / "home"
    assert ls.resolve_unit_dir(
        {"HOME": str(home), "XDG_CONFIG_HOME": ""}
    ) == home / ".config" / "systemd" / "user"
    # Relative XDG_CONFIG_HOME is invalid per XDG spec and falls back to ~/.config.
    assert ls.resolve_unit_dir(
        {"HOME": str(home), "XDG_CONFIG_HOME": "relative/config"}
    ) == home / ".config" / "systemd" / "user"


def test_render_units_content_and_systemd_escaping() -> None:
    timer_text = ls.render_timer_unit("09:05")
    assert timer_text == (
        "[Unit]\n"
        "Description=Nexstep daily email digest timer\n"
        "\n"
        "[Timer]\n"
        "OnCalendar=*-*-* 09:05:00 Asia/Shanghai\n"
        "Persistent=true\n"
        "Unit=nexstep-daily-email.service\n"
        "\n"
        "[Install]\n"
        "WantedBy=timers.target\n"
    )

    root = PurePosixPath("/opt/Nexstep 100% \"Quoted\" $HOME/My 'App'")
    executable = root / "backend" / "job-agent-backend"
    command = ls.build_daily_cycle_command(root=root, frozen=True, executable=executable)
    assert command == [str(executable), *ls.DAILY_CYCLE_ARGS]
    service_text = ls.render_service_unit(root=root, command=command)
    assert "Type=oneshot\n" in service_text
    assert "Environment=JOB_AUTO_ROOT=" in service_text
    assert "WorkingDirectory=/opt/Nexstep 100%% \"Quoted\" $HOME/My 'App'\n" in service_text
    assert (
        'ExecStart="/opt/Nexstep 100%% \\"Quoted\\" $HOME/My \'App\'/backend/'
        'job-agent-backend" daily-cycle --skip-sync --skip-edge --skip-prefilter '
        '--skip-llm --send-email\n'
    ) in service_text

    assert ls.quote_exec_arg("plain") == "plain"
    assert ls.quote_exec_arg("$HOME", expand_env=False) == "$HOME"
    assert ls.quote_exec_arg("two words") == '"two words"'
    assert (
        ls.quote_exec_arg('100% $HOME "q" \\slash')
        == '"100%% $$HOME \\"q\\" \\\\slash"'
    )
    assert ls.escape_unit_path("a%b c") == "a%%b c"
    with pytest.raises(ValueError):
        ls.quote_exec_arg("bad\narg")
    with pytest.raises(ValueError):
        ls.escape_unit_path("bad\rpath")
    with pytest.raises(ValueError):
        ls.escape_unit_path("trailing/\\")
    with pytest.raises(ValueError):
        ls.escape_unit_path("trailing ")
    with pytest.raises(ValueError):
        ls.render_timer_unit("25:99")


def test_build_daily_cycle_command_source_and_frozen(monkeypatch: pytest.MonkeyPatch) -> None:
    root = PurePosixPath("/srv/nexstep app 50%")
    source_python = "/opt/Nexstep-source/.venv/bin/python"
    assert ls.build_daily_cycle_command(root=root, frozen=False, executable=source_python) == [
        source_python,
        "-m",
        "job_agent.cli",
        *ls.DAILY_CYCLE_ARGS,
    ]

    fake_exe = "/opt/Nexstep/resources/backend/job-agent-backend"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", fake_exe, raising=False)
    assert ls.build_daily_cycle_command(root=root) == [fake_exe, *ls.DAILY_CYCLE_ARGS]


def test_enable_writes_units_and_queries_real_systemctl_state(tmp_path: Path) -> None:
    env = {
        "HOME": str(tmp_path / "fake-home"),
        "XDG_CONFIG_HOME": str(tmp_path / "fake-xdg"),
        "PATH": "/usr/bin:/bin",
    }
    root = tmp_path / "Project 50% 'quoted'"
    root.mkdir()
    fake = FakeSystemctl()
    result = ls.configure_linux_schedule(
        enabled=True,
        send_time="07:35",
        root=root,
        env=env,
        runner=fake,
        frozen=True,
        executable='/opt/Nexstep 100% "q"/backend/job-agent-backend',
    )
    unit_dir = tmp_path / "fake-xdg" / "systemd" / "user"
    timer_path = unit_dir / "nexstep-daily-email.timer"
    service_path = unit_dir / "nexstep-daily-email.service"
    assert timer_path.is_file() and service_path.is_file()
    timer_text = timer_path.read_text(encoding="utf-8")
    service_text = service_path.read_text(encoding="utf-8")
    assert "OnCalendar=*-*-* 07:35:00 Asia/Shanghai" in timer_text
    assert "Persistent=true" in timer_text
    assert "WantedBy=timers.target" in timer_text
    assert "Unit=nexstep-daily-email.service" in timer_text
    assert "Type=oneshot" in service_text
    assert "50%% 'quoted'" in service_text
    assert 'ExecStart="/opt/Nexstep 100%% \\"q\\"/backend/job-agent-backend" ' in service_text
    assert (
        "daily-cycle --skip-sync --skip-edge --skip-prefilter --skip-llm --send-email"
        in service_text
    )
    assert [call[2:] for call in fake.calls] == [
        ["daemon-reload"],
        ["enable", "--now", ls.TIMER_NAME],
        ["is-enabled", ls.TIMER_NAME],
        ["is-active", ls.TIMER_NAME],
        ["show", ls.TIMER_NAME, "--property=NextElapseUSecRealtime", "--value"],
    ]
    assert all(call[:2] == ["systemctl", "--user"] for call in fake.calls)
    assert result["status"] == "ok"
    assert result["supported"] is True
    assert result["backend"] == "systemd"
    assert result["enabled"] is True
    assert result["active"] is True
    assert result["state"] == "active"
    assert result["is_enabled"] == "enabled"
    assert result["is_active"] == "active"
    assert result["send_time"] == "07:35"
    assert result["timezone"] == "Asia/Shanghai"
    assert result["next_run"] == "Fri 2027-01-01 07:35:00 CST"
    assert result["installed"] is True
    assert "error" not in result


def test_source_and_appimage_schedule_boundaries(tmp_path: Path) -> None:
    env = {"HOME": str(tmp_path / "home"), "XDG_CONFIG_HOME": str(tmp_path / "xdg")}
    workspace = tmp_path / "isolated workspace"
    source = ls.configure_linux_schedule(
        enabled=True, root=workspace, env=env, runner=FakeSystemctl(),
        frozen=False, executable=str(tmp_path / "code" / ".venv" / "bin" / "python"),
    )
    service_text = (Path(source["unit_dir"]) / ls.SERVICE_NAME).read_text(encoding="utf-8")
    assert "code" in service_text and ".venv" in service_text and "python" in service_text
    assert "Environment=JOB_AUTO_ROOT=" in service_text
    assert ls.quote_exec_arg(workspace) in service_text
    for executable in ("/tmp/.mount_Nexstep/backend/job-agent-backend", "/tmp/appimage_extracted_test/backend/job-agent-backend"):
        with pytest.raises(RuntimeError, match="deb"):
            ls.configure_linux_schedule(
                enabled=True, root=workspace, env=env, runner=FakeSystemctl(),
                frozen=True, executable=executable,
            )


def test_disable_calls_disable_then_removes_units_and_reloads(tmp_path: Path) -> None:
    env = {"HOME": str(tmp_path / "home"), "XDG_CONFIG_HOME": str(tmp_path / "xdg")}
    root = tmp_path / "project"
    fake = FakeSystemctl()
    enabled = ls.configure_linux_schedule(
        enabled=True,
        send_time="07:35",
        root=root,
        env=env,
        runner=fake,
        frozen=True,
        executable="/opt/Nexstep/nexstep",
    )
    unit_dir = Path(enabled["unit_dir"])
    assert (unit_dir / ls.SERVICE_NAME).is_file()
    assert (unit_dir / ls.TIMER_NAME).is_file()
    before = len(fake.calls)

    result = ls.configure_linux_schedule(
        enabled=False,
        send_time="07:35",
        root=root,
        env=env,
        runner=fake,
        frozen=True,
        executable="/opt/Nexstep/nexstep",
    )
    assert [call[2:] for call in fake.calls[before:]] == [
        ["disable", "--now", ls.TIMER_NAME],
        ["daemon-reload"],
        ["is-enabled", ls.TIMER_NAME],
        ["is-active", ls.TIMER_NAME],
        ["show", ls.TIMER_NAME, "--property=NextElapseUSecRealtime", "--value"],
    ]
    assert not (unit_dir / ls.SERVICE_NAME).exists()
    assert not (unit_dir / ls.TIMER_NAME).exists()
    assert result["status"] == "ok"
    assert result["enabled"] is False
    assert result["active"] is False
    assert result["is_enabled"] == "not-found"
    assert result["is_active"] == "inactive"
    assert result["installed"] is False
    assert result["next_run"] == ""


def test_disable_when_units_already_absent_is_idempotent(tmp_path: Path) -> None:
    env = {"HOME": str(tmp_path / "home"), "XDG_CONFIG_HOME": str(tmp_path / "xdg")}
    fake = FakeSystemctl(installed=False)
    result = ls.configure_linux_schedule(
        enabled=False,
        send_time="07:35",
        root=tmp_path / "project",
        env=env,
        runner=fake,
    )
    assert [call[2:] for call in fake.calls] == [
        ["disable", "--now", ls.TIMER_NAME],
        ["daemon-reload"],
        ["is-enabled", ls.TIMER_NAME],
        ["is-active", ls.TIMER_NAME],
        ["show", ls.TIMER_NAME, "--property=NextElapseUSecRealtime", "--value"],
    ]
    assert result["status"] == "ok"
    assert result["enabled"] is False
    assert result["status"] != "error"


def test_query_reports_installed_time_and_disabled_state(tmp_path: Path) -> None:
    unit_dir = tmp_path / "units"
    unit_dir.mkdir()
    (unit_dir / ls.SERVICE_NAME).write_text("[Service]\n", encoding="utf-8")
    (unit_dir / ls.TIMER_NAME).write_text(
        "[Timer]\nOnCalendar=*-*-* 23:15:00 Asia/Shanghai\n", encoding="utf-8"
    )
    fake = FakeSystemctl(enabled_state="disabled", active_state="inactive", installed=True)
    result = ls.query_linux_schedule(
        force_refresh=True,
        unit_dir=unit_dir,
        env={"HOME": str(tmp_path / "home"), "XDG_CONFIG_HOME": str(tmp_path / "xdg")},
        runner=fake,
    )
    assert result["supported"] is True
    assert result["enabled"] is False
    assert result["active"] is False
    assert result["state"] == "inactive"
    assert result["is_enabled"] == "disabled"
    assert result["is_active"] == "inactive"
    assert result["send_time"] == "23:15"
    assert result["timezone"] == "Asia/Shanghai"
    assert result["next_run"] == ""
    assert result["installed"] is True
    assert "error" not in result


def test_user_bus_unavailable_fails_explicitly_without_removing_units(tmp_path: Path) -> None:
    env = {"HOME": str(tmp_path / "home"), "XDG_CONFIG_HOME": str(tmp_path / "xdg")}
    unit_dir = tmp_path / "xdg" / "systemd" / "user"
    bus_error = "Failed to connect to bus: No medium found"
    fake_query = FakeSystemctl(bus_error=bus_error)
    queried = ls.query_linux_schedule(
        force_refresh=True, unit_dir=unit_dir, env=env, runner=fake_query
    )
    assert queried["supported"] is True
    assert queried["enabled"] is False
    assert queried["active"] is False
    assert "user bus unavailable" in queried["error"]
    assert "用户总线" in queried["error"]
    assert "No medium found" in queried["error"]
    assert queried["next_run"] == ""

    fake_enable = FakeSystemctl(bus_error=bus_error)
    with pytest.raises(RuntimeError) as enable_exc:
        ls.configure_linux_schedule(
            enabled=True,
            send_time="16:00",
            root=tmp_path / "project",
            env=env,
            runner=fake_enable,
            frozen=True,
            executable="/opt/Nexstep/nexstep",
        )
    assert "用户总线" in str(enable_exc.value)
    assert "No medium found" in str(enable_exc.value)
    assert all("enable" not in call for call in fake_enable.calls)

    unit_dir.mkdir(parents=True, exist_ok=True)
    for name in (ls.SERVICE_NAME, ls.TIMER_NAME):
        (unit_dir / name).write_text("[Unit]\n", encoding="utf-8")
    fake_disable = FakeSystemctl(bus_error=bus_error)
    with pytest.raises(RuntimeError) as disable_exc:
        ls.configure_linux_schedule(
            enabled=False,
            send_time="16:00",
            root=tmp_path / "project",
            env=env,
            runner=fake_disable,
        )
    assert "用户总线" in str(disable_exc.value)
    assert (unit_dir / ls.SERVICE_NAME).is_file()
    assert (unit_dir / ls.TIMER_NAME).is_file()
    assert all(call[2:] == ["disable", "--now", ls.TIMER_NAME] for call in fake_disable.calls)


def test_settings_store_dispatches_linux_and_ui_copy_is_not_misleading(
    tmp_path: Path,
) -> None:
    env = {"HOME": str(tmp_path / "home"), "XDG_CONFIG_HOME": str(tmp_path / "xdg")}
    fake = FakeSystemctl(next_run="Fri 2027-01-01 18:45:00 CST")
    result = settings_store.configure_daily_email_schedule(
        enabled=True,
        send_time="18:45",
        root=tmp_path / "project",
        platform="linux",
        linux_options={
            "env": env,
            "runner": fake,
            "frozen": True,
            "executable": "/opt/Nexstep/nexstep",
        },
    )
    assert result["status"] == "ok"
    assert result["backend"] == "systemd"
    assert result["enabled"] is True
    assert result["send_time"] == "18:45"
    assert (tmp_path / "xdg" / "systemd" / "user" / ls.TIMER_NAME).is_file()
    assert (tmp_path / "xdg" / "systemd" / "user" / ls.SERVICE_NAME).is_file()

    queried = settings_store.query_daily_email_schedule(
        force_refresh=True,
        platform="linux",
        linux_options={"env": env, "runner": fake},
    )
    assert queried["enabled"] is True
    assert queried["next_run"] == "Fri 2027-01-01 18:45:00 CST"

    unsupported = settings_store.query_daily_email_schedule(platform="unsupported")
    assert unsupported["supported"] is False
    assert "systemd" in unsupported["note"]
    assert "crontab" not in unsupported["note"]

    with pytest.raises(ValueError):
        settings_store.configure_daily_email_schedule(
            enabled=True,
            send_time="25:00",
            root=tmp_path / "project",
            platform="linux",
            linux_options={"env": env, "runner": fake},
        )

    ui_text = (
        Path(__file__).resolve().parents[1] / "src" / "job_agent" / "stage3" / "workbench_ui.py"
    ).read_text(encoding="utf-8")
    assert "当前系统请配合 crontab 使用" not in ui_text
    assert "定时任务状态读取失败" in ui_text
    assert "systemd 用户定时器" in ui_text
