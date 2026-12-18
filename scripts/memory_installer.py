#!/usr/bin/env python3
"""Adaptive Memory & Portrait 独立 Skill 安装/卸载与宿主 Hook 注册器（纯标准库、非破坏式合并）。"""
from __future__ import annotations

import json
import os
import shutil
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
    py = sys.executable or "python3"
    script = (SKILL_ROOT / "hooks" / "adaptive_memory_hook.py").resolve()
    extra = f' --base-dir "{Path(base_dir).expanduser().resolve()}"' if base_dir is not None else ""
    fallback = (
        'printf \'{"decision": ""}\\n\'' if (target == "antigravity" and event == "Stop")
        else ("printf '{}\\n'" if target == "antigravity" else ":")
    )
    return (
        f'if [ -f "{script}" ]; then "{py}" "{script}" --target {target} --event {event}{extra}; '
        f'else {fallback}; fi'
    )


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
                    if not (isinstance(h, dict) and HOOK_MARKER in str(h.get("command") or ""))
                ]
                if new_sub:
                    copied = dict(item)
                    copied["hooks"] = new_sub
                    kept.append(copied)
                continue
            # 扁平格式 {"command": "..."}
            if HOOK_MARKER in str(item.get("command") or ""):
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
    """非破坏式向指定宿主注册 adaptive_memory_hook.py（绝不影响用户原有其他 Hook）。"""
    cfg_path = _host_hook_config_path(target, home=home)
    data = _read_json_obj(cfg_path)
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}

    if target == "antigravity":
        ev_list = events if events is not None else ("SessionStart", "PreInvocation", "Stop")
    else:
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
        entry: dict[str, Any]
        if target == "antigravity":
            entry = {"command": cmd, "timeout": 8}
        else:
            entry = {"hooks": [{"type": "command", "command": cmd, "timeout": 8}]}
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
    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        return {"target": target, "config_path": str(cfg_path), "removed": False}

    target_events = events_only or ("SessionStart", "UserPromptSubmit", "PreInvocation", "Stop")
    changed = False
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

    args = parser.parse_args(argv)
    bdir = Path(args.base_dir).expanduser().resolve() if getattr(args, "base_dir", "") else None

    if args.cmd == "install":
        tgts = [x.strip().lower() for x in args.targets.split(",") if x.strip()]
        res = install_memory_skill(targets=tgts, base_dir=bdir, start_daemon=not args.no_daemon)
    elif args.cmd == "uninstall":
        res = uninstall_memory_skill(args.mode, keep_read=not args.no_keep_read, base_dir=bdir)
    else:
        res = get_install_status(base_dir=bdir)

    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
