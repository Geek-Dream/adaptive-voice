#!/usr/bin/env python3
"""Adaptive Memory & Portrait 独立 Skill 安装/卸载与宿主 Hook 注册器（纯标准库、非破坏式合并）。"""
from __future__ import annotations

import json
import os
import shutil
import shlex
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
for p in (str(SKILL_ROOT), str(SCRIPTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from scripts import (  # noqa: E402
    memory_engine,
    memory_queue_daemon,
    neural_portrait,
)

HOOK_MARKER = "adaptive_memory_hook.py"
LEGACY_HOOK_MARKERS = ("adaptive_memory_hook.py", "scripts/memory_hook.py")
HOOK_SUPPORTED_TARGETS = ("claude", "codex", "antigravity")
ANTIGRAVITY_PLUGIN_KEY = "adaptive-memory"
MANIFEST_FILENAME = "memory_plugin_manifest.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def manifest_path(home: Path | None = None) -> Path:
    base = Path(home).expanduser() if home is not None else Path.home()
    return base / ".local-assistant" / MANIFEST_FILENAME


def _host_hook_config_path(target: str, home: Path | None = None) -> Path:
    base = Path(home).expanduser() if home is not None else Path.home()
    if target == "codex":
        env = os.environ.get("CODEX_HOME", "").strip()
        root = Path(env).expanduser() if (env and home is None) else (base / ".codex")
        return root / "hooks.json"
    if target == "claude":
        env = os.environ.get("CLAUDE_HOME", "").strip()
        root = Path(env).expanduser() if (env and home is None) else (base / ".claude")
        return root / "settings.json"
    if target == "antigravity":
        env = os.environ.get("ANTIGRAVITY_HOME", "").strip()
        root = Path(env).expanduser() if (env and home is None) else (base / ".gemini" / "config")
        return root / "hooks.json"
    raise ValueError(f"暂不支持自动写 Hook 的宿主：{target}")


def _format_hook_cmd(target: str, event: str, base_dir: Path | None = None) -> str:
    script = (SKILL_ROOT / "hooks" / "adaptive_memory_hook.py").resolve()
    argv = [sys.executable or "python3", "-X", "utf8", str(script), "--target", target, "--event", event]
    if base_dir is not None:
        argv.extend(["--base-dir", str(Path(base_dir).expanduser().resolve())])
    if os.name == "nt" and target == "codex":
        # Codex executes Windows hooks using PowerShell.
        quoted = " ".join("'" + part.replace("'", "''") + "'" for part in argv)
        return f"& {quoted}"
    quoted = " ".join(shlex.quote(part) for part in argv)
    fallback = (
        'printf \'{"decision": ""}\\n\'' if target == "antigravity" and event == "Stop"
        else ("printf '{}\\n'" if target == "antigravity" else ":")
    )
    return f"if [ -f {shlex.quote(str(script))} ]; then exec {quoted}; else {fallback}; fi"


def _is_our_command(cmd: Any) -> bool:
    s = str(cmd or "")
    return any(m in s for m in LEGACY_HOOK_MARKERS)


def _strip_our_hooks_from_list(entries: Any) -> list[Any]:
    if not isinstance(entries, list):
        return []
    kept: list[Any] = []
    for item in entries:
        if isinstance(item, dict):
            # Claude / Codex 嵌套格式 {"hooks": [{"type":"command", "command": "..."}]}
            sub = item.get("hooks")
            if isinstance(sub, list):
                new_sub = [
                    h for h in sub
                    if not (isinstance(h, dict) and _is_our_command(h.get("command")))
                ]
                if new_sub:
                    copied = dict(item)
                    copied["hooks"] = new_sub
                    kept.append(copied)
                continue
            # 扁平格式 {"command": "..."}
            if _is_our_command(item.get("command")):
                continue
        kept.append(item)
    return kept


def _read_json_obj(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except Exception:
        return {}


def register_host_hooks(
    target: str,
    *,
    events: tuple[str, ...] | None = None,
    home: Path | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """非破坏式向指定宿主注册 adaptive_memory_hook.py（严格匹配各宿主官方格式，绝不影响第三方 Hook）。"""
    cfg_path = _host_hook_config_path(target, home=home)
    data = _read_json_obj(cfg_path)

    if target == "antigravity":
        ev_list = events if events is not None else ("SessionStart", "PreInvocation", "Stop")
        # Antigravity 官方格式：顶层按插件 key 分组（{"adaptive-memory": {"SessionStart": [{"type":"command",...}]}}）
        # 同时顺手清理误写在顶层 "hooks" 里的旧条目
        if isinstance(data.get("hooks"), dict):
            old_h = data["hooks"]
            for ev in ("SessionStart", "UserPromptSubmit", "PreInvocation", "Stop"):
                if ev in old_h:
                    cleaned = _strip_our_hooks_from_list(old_h[ev])
                    if cleaned:
                        old_h[ev] = cleaned
                    else:
                        old_h.pop(ev, None)
            if not old_h:
                data.pop("hooks", None)
        plugin_block: dict[str, Any] = {}
        for ev in ev_list:
            cmd = _format_hook_cmd(target, ev, base_dir=base_dir)
            plugin_block[ev] = [{"type": "command", "command": cmd, "timeout": 8}]
        data[ANTIGRAVITY_PLUGIN_KEY] = plugin_block
        memory_engine._atomic_write_json(cfg_path, data)
        return {"target": target, "config_path": str(cfg_path), "events": list(ev_list)}

    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}

    ev_list = events if events is not None else ("SessionStart", "UserPromptSubmit", "Stop")

    # 先清理我们自己的旧条目，避免重复
    for ev in ("SessionStart", "UserPromptSubmit", "PreInvocation", "Stop"):
        if ev in hooks:
            cleaned = _strip_our_hooks_from_list(hooks[ev])
            if cleaned:
                hooks[ev] = cleaned
            else:
                hooks.pop(ev, None)

    for ev in ev_list:
        cmd = _format_hook_cmd(target, ev, base_dir=base_dir)
        entry: dict[str, Any] = {"hooks": [{"type": "command", "command": cmd, "timeout": 8}]}
        existing = hooks.get(ev) if isinstance(hooks.get(ev), list) else []
        existing.append(entry)
        hooks[ev] = existing

    data["hooks"] = hooks
    memory_engine._atomic_write_json(cfg_path, data)
    return {"target": target, "config_path": str(cfg_path), "events": list(ev_list)}


def unregister_host_hooks(
    target: str,
    *,
    events_only: tuple[str, ...] | None = None,
    home: Path | None = None,
) -> dict[str, Any]:
    """仅移除本 Skill 挂载的 Hook 条目，完整保留用户其他工具的 Hook。"""
    cfg_path = _host_hook_config_path(target, home=home)
    if not cfg_path.is_file():
        return {"target": target, "config_path": str(cfg_path), "removed": False}
    data = _read_json_obj(cfg_path)
    target_events = events_only or ("SessionStart", "UserPromptSubmit", "PreInvocation", "Stop")
    changed = False

    if target == "antigravity":
        pblock = data.get(ANTIGRAVITY_PLUGIN_KEY)
        if isinstance(pblock, dict):
            for ev in target_events:
                if ev in pblock:
                    pblock.pop(ev, None)
                    changed = True
            if not pblock:
                data.pop(ANTIGRAVITY_PLUGIN_KEY, None)
        # 顺手清理可能残留的顶层 hooks 节点
        if isinstance(data.get("hooks"), dict):
            for ev in target_events:
                if ev in data["hooks"]:
                    before = json.dumps(data["hooks"][ev], ensure_ascii=False)
                    cleaned = _strip_our_hooks_from_list(data["hooks"][ev])
                    if before != json.dumps(cleaned, ensure_ascii=False):
                        changed = True
                        if cleaned:
                            data["hooks"][ev] = cleaned
                        else:
                            data["hooks"].pop(ev, None)
            if not data["hooks"]:
                data.pop("hooks", None)
        if changed:
            memory_engine._atomic_write_json(cfg_path, data)
        return {"target": target, "config_path": str(cfg_path), "removed": changed}

    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return {"target": target, "config_path": str(cfg_path), "removed": False}

    for ev in target_events:
        if ev in hooks:
            before = json.dumps(hooks[ev], ensure_ascii=False)
            cleaned = _strip_our_hooks_from_list(hooks[ev])
            after = json.dumps(cleaned, ensure_ascii=False)
            if before != after:
                changed = True
                if cleaned:
                    hooks[ev] = cleaned
                else:
                    hooks.pop(ev, None)
    if changed:
        data["hooks"] = hooks
        memory_engine._atomic_write_json(cfg_path, data)
    return {"target": target, "config_path": str(cfg_path), "removed": changed}


def install_memory_skill(
    *,
    targets: list[str] | None = None,
    home: Path | None = None,
    base_dir: Path | None = None,
    start_daemon: bool = True,
) -> dict[str, Any]:
    """完整安装 Adaptive Memory & Portrait 独立 Skill。"""
    root = neural_portrait.ensure_portrait_store(base_dir)
    memory_engine.save_config({"write_enabled": True, "read_enabled": True}, base_dir=root)
    memory_queue_daemon.ensure_queue_dirs(root)

    target_list = targets if targets is not None else ["claude", "codex"]
    registered_hooks: list[dict[str, Any]] = []
    synced_protocols: list[str] = []
    for t in target_list:
        if t in {"claude", "codex", "antigravity"}:
            registered_hooks.append(register_host_hooks(t, home=home, base_dir=base_dir))
        if t in memory_engine.KNOWN_AGENT_IDS:
            res = memory_engine.toggle_agent_memory(t, True, home=home, base_dir=root)
            synced_protocols.append(res["path"])

    daemon_info = memory_queue_daemon.start_daemon(root) if start_daemon else memory_queue_daemon.daemon_status(root)

    manifest = {
        "name": "adaptive-voice-memory",
        "version": "2.0.0",
        "installed": True,
        "write_enabled": True,
        "read_enabled": True,
        "repo_dir": str(SKILL_ROOT),
        "storage_dir": str(root),
        "cli_script": str((SKILL_ROOT / "scripts" / "memory_cli.py").resolve()),
        "web_script": str((SKILL_ROOT / "scripts" / "memory_web_server.py").resolve()),
        "installer_script": str(Path(__file__).resolve()),
        "targets": target_list,
        "installed_at": _now_iso(),
    }
    mp = manifest_path(home)
    memory_engine._atomic_write_json(mp, manifest)
    return {
        "ok": True,
        "manifest_path": str(mp),
        "storage_dir": str(root),
        "hooks": registered_hooks,
        "protocols": synced_protocols,
        "daemon": daemon_info,
    }


def uninstall_memory_skill(
    mode: str,
    *,
    keep_read: bool = True,
    home: Path | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """三档安全停用/卸载。

    - `pause_write`: 关闭写入（只读模式），停止写入队列守护并移除 Stop 写入 Hook，不删任何记忆数据。
    - `remove`: 卸载外装 Skill：
        * 若 `keep_read=True`：解除外装关联与写入能力，但保留读取 Hook 与本地记忆数据；
        * 若 `keep_read=False`：清理全部 Hook、规则块与 manifest，仅保留数据文件不动。
    - `purge_all`: 彻底根除：停止守护、清理全部 Hook 与规则块、删除 manifest，并清空记忆数据目录与应急目录。
    """
    m = str(mode or "pause_write").strip().lower()
    if m not in {"pause_write", "remove", "purge_all"}:
        raise ValueError(f"不支持的卸载模式：{mode}")

    root = memory_engine.memory_dir(base_dir)
    mp = manifest_path(home)

    if m == "pause_write":
        memory_engine.save_config({"write_enabled": False, "read_enabled": True}, base_dir=root)
        memory_queue_daemon.stop_daemon(root)
        for t in ("claude", "codex", "antigravity"):
            unregister_host_hooks(t, events_only=("Stop",), home=home)
        if mp.is_file():
            mf = _read_json_obj(mp)
            mf["write_enabled"] = False
            mf["updated_at"] = _now_iso()
            memory_engine._atomic_write_json(mp, mf)
        return {
            "ok": True,
            "mode": "pause_write",
            "message": "已关闭记忆写入与队列守护，保留所有历史记忆及只读权限。",
            "data_preserved": True,
            "read_preserved": True,
        }

    if m == "remove":
        memory_queue_daemon.stop_daemon(root)
        if root.exists():
            memory_engine.save_config({"write_enabled": False, "read_enabled": bool(keep_read)}, base_dir=root)
        for t in ("claude", "codex", "antigravity"):
            if keep_read:
                unregister_host_hooks(t, events_only=("Stop",), home=home)
            else:
                unregister_host_hooks(t, home=home)
        if not keep_read:
            for aid in memory_engine.KNOWN_AGENT_IDS:
                try:
                    memory_engine.toggle_agent_memory(aid, False, home=home, base_dir=root)
                except Exception:
                    pass
        mp.unlink(missing_ok=True)
        return {
            "ok": True,
            "mode": "remove",
            "keep_read": bool(keep_read),
            "data_preserved": True,
            "message": (
                "已移除外装记忆 Skill 并停止写入，按你的选择保留了记忆读取权限与本地数据。"
                if keep_read
                else "已移除外装记忆 Skill、清理全部 Hook 与规则块，本地记忆文件保留在磁盘未删除。"
            ),
        }

    # purge_all：彻底根除
    memory_queue_daemon.stop_daemon(root)
    for t in ("claude", "codex", "antigravity"):
        unregister_host_hooks(t, home=home)
    for aid in memory_engine.KNOWN_AGENT_IDS:
        try:
            memory_engine.toggle_agent_memory(aid, False, home=home, base_dir=root)
        except Exception:
            pass
    mp.unlink(missing_ok=True)
    if root.exists():
        shutil.rmtree(root, ignore_errors=True)
    em_dir = memory_queue_daemon.EMERGENCY_FALLBACK_DIR
    if base_dir is None and em_dir.exists():
        shutil.rmtree(em_dir, ignore_errors=True)
    return {
        "ok": True,
        "mode": "purge_all",
        "data_preserved": False,
        "read_preserved": False,
        "message": "已彻底根除外装记忆 Skill、全部 Hook、规则块及本地记忆数据。",
    }


def detect_local_hosts(home: Path | None = None) -> list[dict[str, Any]]:
    """自动检测本机已安装的主流 Agent 宿主，供安装向导自动预勾选。"""
    base = Path(home).expanduser() if home is not None else Path.home()
    candidates = [
        {"id": "claude", "label": "Claude Code", "dir": base / ".claude", "hook_supported": True},
        {"id": "codex", "label": "Codex", "dir": base / ".codex", "hook_supported": True},
        {"id": "antigravity", "label": "Antigravity", "dir": base / ".gemini" / "config", "hook_supported": True},
        {"id": "opencode", "label": "OpenCode", "dir": base / ".config" / "opencode", "hook_supported": False},
    ]
    out: list[dict[str, Any]] = []
    for c in candidates:
        detected = c["dir"].exists()
        out.append(
            {
                "id": c["id"],
                "label": c["label"],
                "detected": detected,
                "hook_supported": c["hook_supported"],
                "default_checked": detected or c["id"] in {"claude", "codex"},
            }
        )
    return out


def _expected_events(target: str) -> tuple[str, ...]:
    if target == "antigravity":
        return ("SessionStart", "PreInvocation", "Stop")
    return ("SessionStart", "UserPromptSubmit", "Stop")


def _extract_our_commands(entries: Any) -> list[str]:
    if not isinstance(entries, list):
        return []
    cmds: list[str] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        sub = item.get("hooks")
        if isinstance(sub, list):
            for h in sub:
                if isinstance(h, dict) and _is_our_command(h.get("command")):
                    cmds.append(str(h.get("command") or ""))
        elif _is_our_command(item.get("command")):
            cmds.append(str(item.get("command") or ""))
    return cmds


def _dry_run_hook(target: str, base_dir: Path | None = None) -> tuple[bool, str]:
    """真实拉起一次 adaptive_memory_hook.py 子进程做协议与退出码自检（绝不改数据）。"""
    import subprocess

    script = (SKILL_ROOT / "hooks" / "adaptive_memory_hook.py").resolve()
    if not script.is_file():
        return False, f"Hook 脚本不存在：{script}"
    cmd = [sys.executable or "python3", str(script), "--target", target, "--event", "SessionStart", "--no-auto-daemon"]
    if base_dir is not None:
        cmd.extend(["--base-dir", str(Path(base_dir).expanduser().resolve())])
    try:
        proc = subprocess.run(
            cmd,
            input=json.dumps({"hook_event_name": "SessionStart"}),
            encoding="utf-8",
            capture_output=True,
            timeout=6,
        )
        if proc.returncode != 0:
            return False, f"退出码 {proc.returncode}：{(proc.stderr or proc.stdout).strip()[:120]}"
        out = proc.stdout.strip()
        if out:
            json.loads(out)
        return True, "协议干跑校验通过"
    except Exception as exc:
        return False, f"干跑异常：{exc}"


def diagnose_host_hooks(
    target: str,
    *,
    home: Path | None = None,
    base_dir: Path | None = None,
    run_dry_check: bool = False,
) -> dict[str, Any]:
    """全面诊断单个宿主的 Hook 健康状况：JSON 完整性、重复注册、脚本路径失效、事件缺失。"""
    cfg_path = _host_hook_config_path(target, home=home)
    expected = list(_expected_events(target))
    current_script = str((SKILL_ROOT / "hooks" / "adaptive_memory_hook.py").resolve())
    label = memory_engine.AGENT_LABELS.get(target, target)

    if not cfg_path.is_file():
        return {
            "target": target,
            "label": label,
            "config_path": str(cfg_path),
            "config_exists": False,
            "status": "not_installed",
            "expected_events": expected,
            "registered_events": [],
            "duplicate_events": [],
            "stale_path_events": [],
            "missing_events": expected,
            "issues": ["尚未挂载记忆 Hook 触发器"],
            "dry_run_ok": None,
            "dry_run_detail": "",
        }

    issues: list[str] = []
    try:
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("配置文件根节点不是 JSON 对象")
    except Exception as exc:
        return {
            "target": target,
            "label": label,
            "config_path": str(cfg_path),
            "config_exists": True,
            "status": "broken",
            "expected_events": expected,
            "registered_events": [],
            "duplicate_events": [],
            "stale_path_events": [],
            "missing_events": expected,
            "issues": [f"配置文件 JSON 损坏：{exc}"],
            "dry_run_ok": False,
            "dry_run_detail": str(exc),
        }

    if target == "antigravity":
        hooks = raw.get(ANTIGRAVITY_PLUGIN_KEY)
        if hooks is None:
            hooks = {}
        elif not isinstance(hooks, dict):
            issues.append(f"{ANTIGRAVITY_PLUGIN_KEY} 节点格式异常（非对象），需要修复")
            hooks = {}
    else:
        hooks = raw.get("hooks")
        if hooks is None:
            hooks = {}
        elif not isinstance(hooks, dict):
            issues.append("hooks 字段格式异常（非对象），需要修复")
            hooks = {}

    registered: list[str] = []
    duplicates: list[str] = []
    stale_paths: list[str] = []
    missing: list[str] = []
    has_legacy = False

    for ev in expected:
        cmds = _extract_our_commands(hooks.get(ev))
        if not cmds:
            missing.append(ev)
            continue
        registered.append(ev)
        if len(cmds) > 1:
            duplicates.append(ev)
            issues.append(f"{ev} 事件重复注册了 {len(cmds)} 条记忆 Hook")
        for c in cmds:
            if "scripts/memory_hook.py" in c:
                has_legacy = True
                stale_paths.append(ev)
            elif current_script not in c:
                stale_paths.append(ev)
                issues.append(f"{ev} 事件指向旧路径或无效脚本路径")

    if has_legacy:
        issues.append("检测到已弃用的旧版 AgentRelay 内置 scripts/memory_hook.py 残留")

    stale_paths = sorted(set(stale_paths))
    if not registered and not issues:
        status = "not_installed"
        issues.append("尚未挂载记忆 Hook 触发器")
    elif issues or (registered and missing):
        if missing and registered:
            issues.append(f"缺少事件：{', '.join(missing)}")
        status = "broken" if stale_paths or has_legacy else "degraded"
    else:
        status = "healthy"

    dry_ok: bool | None = None
    dry_detail = ""
    if run_dry_check and status != "not_installed":
        dry_ok, dry_detail = _dry_run_hook(target, base_dir=base_dir)
        if not dry_ok:
            status = "broken"
            issues.append(f"协议自检失败：{dry_detail}")

    return {
        "target": target,
        "label": label,
        "config_path": str(cfg_path),
        "config_exists": True,
        "status": status,
        "expected_events": expected,
        "registered_events": registered,
        "duplicate_events": duplicates,
        "stale_path_events": stale_paths,
        "missing_events": missing,
        "issues": issues,
        "dry_run_ok": dry_ok,
        "dry_run_detail": dry_detail,
    }


def diagnose_all_hooks(
    targets: list[str] | None = None,
    *,
    home: Path | None = None,
    base_dir: Path | None = None,
    run_dry_check: bool = False,
) -> list[dict[str, Any]]:
    t_list = [t for t in (targets or list(HOOK_SUPPORTED_TARGETS)) if t in HOOK_SUPPORTED_TARGETS]
    return [diagnose_host_hooks(t, home=home, base_dir=base_dir, run_dry_check=run_dry_check) for t in t_list]


def repair_host_hooks(
    targets: list[str] | None = None,
    *,
    home: Path | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """智能体检并修复 Hook：修损坏结构、去重、修失效路径、补齐缺失事件，严格保留第三方 Hook。"""
    t_list = [t for t in (targets or list(HOOK_SUPPORTED_TARGETS)) if t in HOOK_SUPPORTED_TARGETS]
    results: list[dict[str, Any]] = []
    repaired_count = 0

    for t in t_list:
        diag = diagnose_host_hooks(t, home=home, base_dir=base_dir, run_dry_check=True)
        cfg_path = _host_hook_config_path(t, home=home)
        if diag["status"] == "not_installed" and not targets:
            results.append({"target": t, "action": "skipped_not_installed", "before": diag, "after": diag})
            continue
        if diag["status"] == "healthy":
            results.append({"target": t, "action": "already_healthy", "before": diag, "after": diag})
            continue

        # 若配置文件 JSON 损坏，先备份坏文件再重建安全结构
        if cfg_path.is_file():
            try:
                parsed = json.loads(cfg_path.read_text(encoding="utf-8"))
                if not isinstance(parsed, dict):
                    raise ValueError("not dict")
            except Exception:
                bak = cfg_path.with_suffix(cfg_path.suffix + ".corrupt.bak")
                shutil.copy2(cfg_path, bak)
                memory_engine._atomic_write_json(cfg_path, {"hooks": {}})

        register_host_hooks(t, home=home, base_dir=base_dir)
        try:
            memory_engine.toggle_agent_memory(t, True, home=home, base_dir=base_dir)
        except Exception:
            pass
        after = diagnose_host_hooks(t, home=home, base_dir=base_dir, run_dry_check=True)
        repaired_count += 1
        results.append({"target": t, "action": "repaired", "before": diag, "after": after})

    return {
        "ok": True,
        "repaired_count": repaired_count,
        "results": results,
        "diagnostics": diagnose_all_hooks(home=home, base_dir=base_dir),
    }


def rewrite_host_hooks(
    targets: list[str] | None = None,
    *,
    home: Path | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """强制重写 Hook：彻底清空所有旧记忆 Hook（含遗留残留），用当前最新路径全新重写并干跑校验（保留第三方 Hook）。"""
    t_list = [t for t in (targets or ["claude", "codex"]) if t in HOOK_SUPPORTED_TARGETS]
    rewritten: list[dict[str, Any]] = []
    for t in t_list:
        unregister_host_hooks(t, home=home)
        reg = register_host_hooks(t, home=home, base_dir=base_dir)
        try:
            memory_engine.toggle_agent_memory(t, True, home=home, base_dir=base_dir)
        except Exception:
            pass
        diag = diagnose_host_hooks(t, home=home, base_dir=base_dir, run_dry_check=True)
        rewritten.append({"target": t, "registered": reg, "diagnosis": diag})

    return {
        "ok": all(item["diagnosis"]["status"] == "healthy" for item in rewritten),
        "rewritten_count": len(rewritten),
        "results": rewritten,
        "diagnostics": diagnose_all_hooks(home=home, base_dir=base_dir),
    }


def delete_host_hooks(
    targets: list[str] | None = None,
    *,
    write_only: bool = False,
    remove_protocol: bool = False,
    home: Path | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """精准删除指定宿主的记忆 Hook 触发器（不删除任何本地记忆数据，绝不误删第三方 Hook）。"""
    t_list = [t for t in (targets or list(HOOK_SUPPORTED_TARGETS)) if t in HOOK_SUPPORTED_TARGETS]
    events_only = ("Stop",) if write_only else None
    deleted: list[dict[str, Any]] = []
    for t in t_list:
        res = unregister_host_hooks(t, events_only=events_only, home=home)
        if remove_protocol and not write_only:
            try:
                memory_engine.toggle_agent_memory(t, False, home=home, base_dir=base_dir)
            except Exception:
                pass
        deleted.append(res)

    return {
        "ok": True,
        "write_only": bool(write_only),
        "data_preserved": True,
        "deleted": deleted,
        "diagnostics": diagnose_all_hooks(home=home, base_dir=base_dir),
        "message": (
            f"已删除 {', '.join(t_list)} 的 Stop 写入触发器（读取 Hook 与全部本地数据保留）"
            if write_only
            else f"已删除 {', '.join(t_list)} 的全部记忆 Hook 触发器（本地记忆数据完整保留，随时可一键重写恢复）"
        ),
    }


def get_install_status(home: Path | None = None, base_dir: Path | None = None) -> dict[str, Any]:
    mp = manifest_path(home)
    mf = _read_json_obj(mp) if mp.is_file() else {}
    installed = bool(mf.get("installed"))
    root = memory_engine.memory_dir(base_dir)
    cfg = memory_engine.load_config(root) if root.exists() else {}
    daemon = memory_queue_daemon.daemon_status(root) if root.exists() else {"running": False}
    return {
        "installed": installed,
        "manifest": mf,
        "storage_dir": str(root),
        "targets": list(mf.get("targets") or []),
        "detected_hosts": detect_local_hosts(home),
        "hook_diagnostics": diagnose_all_hooks(home=home, base_dir=root),
        "write_enabled": bool(cfg.get("write_enabled", False)) if installed else False,
        "read_enabled": bool(cfg.get("read_enabled", False)),
        "daemon_running": bool(daemon.get("running")),
        "repo_dir": str(SKILL_ROOT),
    }


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Adaptive Memory Skill Installer")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_in = sub.add_parser("install")
    p_in.add_argument("--targets", default="claude,codex")
    p_in.add_argument("--base-dir", default="")
    p_in.add_argument("--no-daemon", action="store_true")

    p_un = sub.add_parser("uninstall")
    p_un.add_argument("--mode", choices=("pause_write", "remove", "purge_all"), required=True)
    p_un.add_argument("--no-keep-read", action="store_true")
    p_un.add_argument("--base-dir", default="")

    p_st = sub.add_parser("status")
    p_st.add_argument("--base-dir", default="")

    p_hc = sub.add_parser("hook-check", help="体检所有宿主的 Hook 健康状况")
    p_hc.add_argument("--targets", default="")
    p_hc.add_argument("--dry-run", action="store_true")
    p_hc.add_argument("--base-dir", default="")

    p_hr = sub.add_parser("hook-repair", help="一键修复重复、失效路径、缺事件或损坏结构的 Hook")
    p_hr.add_argument("--targets", default="")
    p_hr.add_argument("--base-dir", default="")

    p_hw = sub.add_parser("hook-rewrite", help="强制清空旧 Hook 并全新重写标准三事件 Hook")
    p_hw.add_argument("--targets", default="claude,codex")
    p_hw.add_argument("--base-dir", default="")

    p_hd = sub.add_parser("hook-delete", help="仅删除记忆 Hook 触发器（保留本地记忆数据）")
    p_hd.add_argument("--targets", default="")
    p_hd.add_argument("--write-only", action="store_true", help="仅删除 Stop 写入触发，保留读取 Hook")
    p_hd.add_argument("--remove-protocol", action="store_true", help="同时清理 CLAUDE.md/AGENTS.md 协议块")
    p_hd.add_argument("--base-dir", default="")

    args = parser.parse_args(argv)
    bdir = Path(args.base_dir).expanduser().resolve() if getattr(args, "base_dir", "") else None

    if args.cmd == "install":
        tgts = [x.strip().lower() for x in args.targets.split(",") if x.strip()]
        res = install_memory_skill(targets=tgts, base_dir=bdir, start_daemon=not args.no_daemon)
    elif args.cmd == "uninstall":
        res = uninstall_memory_skill(args.mode, keep_read=not args.no_keep_read, base_dir=bdir)
    elif args.cmd == "hook-check":
        tgts = [x.strip().lower() for x in args.targets.split(",") if x.strip()] or None
        res = {"diagnostics": diagnose_all_hooks(targets=tgts, base_dir=bdir, run_dry_check=args.dry_run)}
    elif args.cmd == "hook-repair":
        tgts = [x.strip().lower() for x in args.targets.split(",") if x.strip()] or None
        res = repair_host_hooks(targets=tgts, base_dir=bdir)
    elif args.cmd == "hook-rewrite":
        tgts = [x.strip().lower() for x in args.targets.split(",") if x.strip()]
        res = rewrite_host_hooks(targets=tgts, base_dir=bdir)
    elif args.cmd == "hook-delete":
        tgts = [x.strip().lower() for x in args.targets.split(",") if x.strip()] or None
        res = delete_host_hooks(targets=tgts, write_only=args.write_only, remove_protocol=args.remove_protocol, base_dir=bdir)
    else:
        res = get_install_status(base_dir=bdir)

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
