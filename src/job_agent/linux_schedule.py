"""Linux (systemd --user) daily email timer management for Nexstep."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from .config import get_project_root

SERVICE_NAME = "nexstep-daily-email.service"
TIMER_NAME = "nexstep-daily-email.timer"
UNIT_STEM = "nexstep-daily-email"
TIMEZONE = "Asia/Shanghai"
DEFAULT_TIME = "16:00"
DAILY_CYCLE_ARGS = (
    "daily-cycle",
    "--skip-sync",
    "--skip-edge",
    "--skip-prefilter",
    "--skip-llm",
    "--send-email",
)
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_SAFE_EXEC_ARG_RE = re.compile(r"^[A-Za-z0-9_@%+=:,./$~-]+$")
_ENABLED_STATES = frozenset(
    {
        "enabled",
        "enabled-runtime",
        "linked",
        "linked-runtime",
        "alias",
        "masked",
        "masked-runtime",
        "static",
        "indirect",
        "disabled",
        "generated",
        "transient",
        "not-found",
    }
)
_ACTIVE_STATES = frozenset(
    {
        "active",
        "reloading",
        "inactive",
        "failed",
        "activating",
        "deactivating",
        "maintenance",
        "refreshing",
    }
)
_BUS_ERROR_MARKERS = (
    "failed to connect to bus",
    "no medium found",
    "connection refused",
    "could not connect",
    "dbus",
    "user bus unavailable",
)
_CACHE_TTL_SEC = 60.0
_CACHE_LOCK = threading.Lock()
_QUERY_CACHE: dict[tuple[str, str, float], tuple[float, dict[str, Any]]] = {}

SystemctlRunner = Callable[[list[str]], Any]


class LinuxScheduleError(RuntimeError):
    """Raised when the systemd user manager cannot be queried or changed."""


def _validate_send_time(send_time: str) -> str:
    clean_time = (send_time or DEFAULT_TIME).strip()
    if not _TIME_RE.match(clean_time):
        raise ValueError(f"时间格式须为 HH:MM（例如 16:00），收到：{send_time!r}")
    return clean_time


def resolve_unit_dir(
    env: Mapping[str, str] | None = None,
) -> Path:
    """Resolve the per-user systemd unit directory from XDG/HOME."""
    env_map = os.environ if env is None else env
    xdg_raw = str(env_map.get("XDG_CONFIG_HOME") or "").strip()
    xdg_path = Path(xdg_raw).expanduser() if xdg_raw else None
    if xdg_path is not None and xdg_path.is_absolute():
        base = xdg_path
    else:
        home_raw = str(env_map.get("HOME") or "").strip()
        home = Path(home_raw).expanduser() if home_raw else Path.home()
        base = home / ".config"
    return base / "systemd" / "user"


def _reject_control_chars(value: str, *, label: str) -> None:
    if "\n" in value or "\r" in value or "\x00" in value:
        raise ValueError(f"{label} 不能包含换行或 NUL 字符")
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value):
        raise ValueError(f"{label} 不能包含控制字符")


def escape_unit_path(value: str | os.PathLike[str]) -> str:
    """Escape a path for a single-line unit setting such as WorkingDirectory.

    WorkingDirectory is not quoted/unquoted by systemd, so spaces and quotes must
    stay literal; only specifier expansion ("%") has to be escaped.
    """
    text = os.fspath(value)
    _reject_control_chars(text, label="路径")
    if text != text.strip() or text.endswith("\\"):
        raise ValueError("工作区路径不能以空白或反斜杠结尾")
    return text.replace("%", "%%")


def quote_exec_arg(
    value: str | os.PathLike[str],
    *,
    expand_env: bool = True,
) -> str:
    """Quote one ExecStart argument using systemd command-line rules.

    Specifier (%) expansion is disabled by doubling. Environment-variable ($) expansion
    is disabled by doubling only for arguments (systemd never expands variables in the
    executable token itself). Quoting/backslash escaping preserves spaces, quotes and
    backslashes.
    """
    text = os.fspath(value)
    _reject_control_chars(text, label="命令参数")
    escaped = text.replace("%", "%%")
    if expand_env:
        escaped = escaped.replace("$", "$$")
    if escaped and _SAFE_EXEC_ARG_RE.match(escaped):
        return escaped
    quoted = []
    for ch in escaped:
        if ch == "\\":
            quoted.append("\\\\")
        elif ch == '"':
            quoted.append('\\"')
        elif ch == "\t":
            quoted.append("\\t")
        else:
            quoted.append(ch)
    return '"' + "".join(quoted) + '"'


def _absolute_executable(value: str | os.PathLike[str]) -> str:
    text = os.fspath(value)
    _reject_control_chars(text, label="可执行文件路径")
    if os.path.isabs(text) or re.match(r"^[A-Za-z]:[\\/]", text):
        return text
    return os.path.abspath(text)


def build_daily_cycle_command(
    *,
    root: str | os.PathLike[str],
    frozen: bool | None = None,
    executable: str | os.PathLike[str] | None = None,
) -> list[str]:
    """Build the command frozen/source installs should run for the daily cycle."""
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else bool(frozen)
    if is_frozen:
        exe = _absolute_executable(sys.executable if executable is None else executable)
        return [exe, *DAILY_CYCLE_ARGS]
    python = _absolute_executable(sys.executable if executable is None else executable)
    return [os.fspath(python), "-m", "job_agent.cli", *DAILY_CYCLE_ARGS]


def render_service_unit(
    *,
    root: str | os.PathLike[str],
    command: Sequence[str | os.PathLike[str]],
    description: str = "Nexstep daily email digest",
) -> str:
    if not command:
        raise ValueError("ExecStart 命令不能为空")
    exec_line = " ".join(
        quote_exec_arg(part, expand_env=index != 0) for index, part in enumerate(command)
    )
    working_dir = escape_unit_path(root)
    lines = [
        "[Unit]",
        f"Description={description}",
        "",
        "[Service]",
        "Type=oneshot",
        f"WorkingDirectory={working_dir}",
        f"Environment=JOB_AUTO_ROOT={quote_exec_arg(root)}",
        f"ExecStart={exec_line}",
        "",
    ]
    return "\n".join(lines)


def render_timer_unit(
    send_time: str = DEFAULT_TIME,
    *,
    description: str = "Nexstep daily email digest timer",
) -> str:
    clean_time = _validate_send_time(send_time)
    lines = [
        "[Unit]",
        f"Description={description}",
        "",
        "[Timer]",
        f"OnCalendar=*-*-* {clean_time}:00 {TIMEZONE}",
        "Persistent=true",
        f"Unit={SERVICE_NAME}",
        "",
        "[Install]",
        "WantedBy=timers.target",
        "",
    ]
    return "\n".join(lines)


def render_units(
    *,
    send_time: str = DEFAULT_TIME,
    root: str | os.PathLike[str],
    frozen: bool | None = None,
    executable: str | os.PathLike[str] | None = None,
) -> dict[str, str]:
    clean_time = _validate_send_time(send_time)
    command = build_daily_cycle_command(root=root, frozen=frozen, executable=executable)
    return {
        SERVICE_NAME: render_service_unit(root=root, command=command),
        TIMER_NAME: render_timer_unit(clean_time),
    }


def _write_unit_file(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    try:
        path.chmod(0o644)
    except OSError:
        pass


def write_units(unit_dir: Path, units: Mapping[str, str]) -> tuple[Path, Path]:
    service_path = unit_dir / SERVICE_NAME
    timer_path = unit_dir / TIMER_NAME
    _write_unit_file(service_path, units[SERVICE_NAME])
    _write_unit_file(timer_path, units[TIMER_NAME])
    return service_path, timer_path


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)


def _proc_fields(proc: Any) -> tuple[int, str, str]:
    returncode = getattr(proc, "returncode", 1)
    try:
        rc = int(returncode)
    except (TypeError, ValueError):
        rc = 1
    return rc, _text(getattr(proc, "stdout", "")), _text(getattr(proc, "stderr", ""))


def _looks_like_bus_error(detail: str) -> bool:
    lowered = detail.lower()
    return any(marker in lowered for marker in _BUS_ERROR_MARKERS)


def _format_failure(action: str, proc: Any) -> str:
    rc, stdout, stderr = _proc_fields(proc)
    detail = stderr.strip() or stdout.strip()
    if _looks_like_bus_error(detail):
        return (
            f"无法连接 systemd 用户总线（user bus unavailable）："
            f"systemctl --user {action} 失败（退出码 {rc}）：{detail}"
        )
    return f"systemctl --user {action} 失败（退出码 {rc}）：{detail or '无输出'}"


def _run_systemctl(
    args: Sequence[str],
    *,
    systemctl: str,
    env: Mapping[str, str],
    runner: SystemctlRunner | None,
    timeout: float,
) -> Any:
    command = [systemctl, "--user", *args]
    action = " ".join(args)
    try:
        if runner is not None:
            return runner(command)
        return subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env=dict(env),
        )
    except subprocess.TimeoutExpired as exc:
        raise LinuxScheduleError(
            f"systemctl --user {action} 执行超时（超时阈值 {timeout:g}s）"
        ) from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise LinuxScheduleError(
            f"无法执行 systemctl --user {action}（需要可用的 systemd 用户会话）：{exc}"
        ) from exc


def _parse_state(proc: Any, valid_states: frozenset[str], action: str) -> str:
    _rc, stdout, _stderr = _proc_fields(proc)
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    token = lines[-1] if lines else ""
    if token in valid_states:
        return token
    raise LinuxScheduleError(_format_failure(action, proc))


def _parse_next_run(proc: Any) -> str:
    rc, stdout, _stderr = _proc_fields(proc)
    if rc != 0:
        raise LinuxScheduleError(_format_failure("show " + TIMER_NAME, proc))
    lines = [line.strip() for line in stdout.splitlines() if line.strip()]
    if not lines:
        return ""
    value = lines[-1]
    if value.startswith("NextElapseUSecRealtime="):
        value = value.split("=", 1)[1].strip()
    if value.lower() in {"n/a", "na", "-", "0", "none"}:
        return ""
    return value


def _installed_send_time(timer_path: Path) -> str:
    try:
        text = timer_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return DEFAULT_TIME
    match = re.search(
        r"(?m)^\s*OnCalendar\s*=.*?\b([01]\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?",
        text,
    )
    if not match:
        return DEFAULT_TIME
    return f"{match.group(1)}:{match.group(2)}"


def _query_uncached(
    *,
    unit_dir: Path,
    env: Mapping[str, str],
    systemctl: str,
    runner: SystemctlRunner | None,
    timeout: float,
) -> dict[str, Any]:
    timer_path = unit_dir / TIMER_NAME
    service_path = unit_dir / SERVICE_NAME
    base: dict[str, Any] = {
        "supported": True,
        "platform": "linux",
        "backend": "systemd",
        "timer_name": TIMER_NAME,
        "service_name": SERVICE_NAME,
        "task_name": TIMER_NAME,
        "unit_dir": os.fspath(unit_dir),
        "timer_path": os.fspath(timer_path),
        "service_path": os.fspath(service_path),
        "installed": timer_path.is_file() and service_path.is_file(),
        "send_time": _installed_send_time(timer_path),
        "timezone": TIMEZONE,
        "next_run": "",
        "next_trigger": "",
    }
    common = {
        "systemctl": systemctl,
        "env": env,
        "runner": runner,
        "timeout": timeout,
    }
    try:
        enabled_proc = _run_systemctl(["is-enabled", TIMER_NAME], **common)
        enabled_state = _parse_state(enabled_proc, _ENABLED_STATES, f"is-enabled {TIMER_NAME}")
        active_proc = _run_systemctl(["is-active", TIMER_NAME], **common)
        active_state = _parse_state(active_proc, _ACTIVE_STATES, f"is-active {TIMER_NAME}")
        show_proc = _run_systemctl(
            [
                "show",
                TIMER_NAME,
                "--property=NextElapseUSecRealtime",
                "--value",
            ],
            **common,
        )
        next_run = _parse_next_run(show_proc)
    except LinuxScheduleError as exc:
        return {
            **base,
            "enabled": False,
            "active": False,
            "state": "error",
            "is_enabled": "unknown",
            "is_active": "unknown",
            "next_run": "",
            "next_trigger": "",
            "error": str(exc),
        }
    return {
        **base,
        "enabled": enabled_state in {"enabled", "enabled-runtime"},
        "active": active_state == "active",
        "state": active_state,
        "is_enabled": enabled_state,
        "is_active": active_state,
        "next_run": next_run,
        "next_trigger": next_run,
    }


def _cache_key(unit_dir: Path, systemctl: str, timeout: float) -> tuple[str, str, float]:
    return (os.fspath(unit_dir), systemctl, float(timeout))


def _clear_cache(unit_dir: Path | None = None) -> None:
    with _CACHE_LOCK:
        if unit_dir is None:
            _QUERY_CACHE.clear()
            return
        prefix = os.fspath(unit_dir)
        for key in [key for key in _QUERY_CACHE if key[0] == prefix]:
            _QUERY_CACHE.pop(key, None)


def query_linux_schedule(
    *,
    force_refresh: bool = False,
    unit_dir: Path | None = None,
    env: Mapping[str, str] | None = None,
    systemctl: str | None = None,
    runner: SystemctlRunner | None = None,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Query the real systemd user timer state via is-enabled/is-active/show."""
    env_map = dict(os.environ if env is None else env)
    resolved_unit_dir = Path(unit_dir) if unit_dir is not None else resolve_unit_dir(env_map)
    resolved_systemctl = systemctl or "systemctl"
    cacheable = runner is None
    key = _cache_key(resolved_unit_dir, resolved_systemctl, timeout)
    if cacheable and not force_refresh:
        now = time.monotonic()
        with _CACHE_LOCK:
            cached = _QUERY_CACHE.get(key)
            if cached is not None and (now - cached[0]) < _CACHE_TTL_SEC:
                return dict(cached[1])
    result = _query_uncached(
        unit_dir=resolved_unit_dir,
        env=env_map,
        systemctl=resolved_systemctl,
        runner=runner,
        timeout=timeout,
    )
    if cacheable:
        if "error" in result:
            _clear_cache(resolved_unit_dir)
        else:
            with _CACHE_LOCK:
                _QUERY_CACHE[key] = (time.monotonic(), dict(result))
    return result


def configure_linux_schedule(
    *,
    enabled: bool,
    send_time: str = DEFAULT_TIME,
    root: str | os.PathLike[str] | None = None,
    unit_dir: Path | None = None,
    env: Mapping[str, str] | None = None,
    systemctl: str | None = None,
    runner: SystemctlRunner | None = None,
    timeout: float = 10.0,
    frozen: bool | None = None,
    executable: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Enable or disable the daily email systemd --user timer."""
    clean_time = _validate_send_time(send_time)
    env_map = dict(os.environ if env is None else env)
    resolved_unit_dir = Path(unit_dir) if unit_dir is not None else resolve_unit_dir(env_map)
    resolved_systemctl = systemctl or "systemctl"
    if root is None:
        root_path = get_project_root()
    elif isinstance(root, (str, bytes)):
        root_path = Path(root)
    else:
        root_path = root
    resolved_root = root_path
    if not root_path.is_absolute():
        resolved_root = root_path.absolute()
    common = {
        "systemctl": resolved_systemctl,
        "env": env_map,
        "runner": runner,
        "timeout": timeout,
    }
    if enabled:
        executable_path = os.fspath(executable if executable is not None else sys.executable)
        normalized_executable = executable_path.replace("\\", "/")
        transient_backend = (
            "/tmp/.mount_" in normalized_executable
            or "/tmp/appimage_extracted_" in normalized_executable
            or str(env_map.get("APPIMAGE") or "").endswith(".AppImage")
        )
        is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else bool(frozen)
        if is_frozen and transient_backend:
            raise LinuxScheduleError(
                "AppImage 的后端位于临时挂载/解包目录，退出后无法可靠执行定时邮件。"
                "请安装本版本的 deb 包，或在普通 Ubuntu 源码运行方式下启用每日邮件。"
            )
        units = render_units(
            send_time=clean_time,
            root=resolved_root,
            frozen=is_frozen,
            executable=executable,
        )
        write_units(resolved_unit_dir, units)
        reload_proc = _run_systemctl(["daemon-reload"], **common)
        if _proc_fields(reload_proc)[0] != 0:
            _clear_cache(resolved_unit_dir)
            raise LinuxScheduleError(_format_failure("daemon-reload", reload_proc))
        enable_proc = _run_systemctl(["enable", "--now", TIMER_NAME], **common)
        if _proc_fields(enable_proc)[0] != 0:
            _clear_cache(resolved_unit_dir)
            raise LinuxScheduleError(
                _format_failure(f"enable --now {TIMER_NAME}", enable_proc)
            )
        result = query_linux_schedule(
            force_refresh=True,
            unit_dir=resolved_unit_dir,
            env=env_map,
            systemctl=resolved_systemctl,
            runner=runner,
            timeout=timeout,
        )
        if result.get("error"):
            raise LinuxScheduleError(
                f"已执行 enable --now，但查询 systemd 定时器状态失败：{result['error']}"
            )
        return {"status": "ok", **result}
    disable_proc = _run_systemctl(["disable", "--now", TIMER_NAME], **common)
    if _proc_fields(disable_proc)[0] != 0:
        _rc, stdout, stderr = _proc_fields(disable_proc)
        detail = stderr.strip() or stdout.strip()
        missing_unit = "does not exist" in detail.lower() and "unit file" in detail.lower()
        if not missing_unit:
            _clear_cache(resolved_unit_dir)
            raise LinuxScheduleError(
                _format_failure(f"disable --now {TIMER_NAME}", disable_proc)
            )
    for unit_path in (resolved_unit_dir / TIMER_NAME, resolved_unit_dir / SERVICE_NAME):
        try:
            unit_path.unlink()
        except FileNotFoundError:
            pass
    reload_proc = _run_systemctl(["daemon-reload"], **common)
    if _proc_fields(reload_proc)[0] != 0:
        _clear_cache(resolved_unit_dir)
        raise LinuxScheduleError(_format_failure("daemon-reload", reload_proc))
    result = query_linux_schedule(
        force_refresh=True,
        unit_dir=resolved_unit_dir,
        env=env_map,
        systemctl=resolved_systemctl,
        runner=runner,
        timeout=timeout,
    )
    if result.get("error"):
        raise LinuxScheduleError(result["error"])
    return {"status": "ok", **result}
