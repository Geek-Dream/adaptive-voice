#!/usr/bin/env python3
"""Adaptive Voice 独立跨平台安装、Hook 注册、初始化与体检工具（纯标准库，支持 macOS / Linux / Windows）。

特性：
- 零外部依赖，脱离 AgentRelay 可独立完整运行。
- 升级绝不覆盖用户已填写的 `profiles/default.md` 或 `profiles/agents/*.md`，
  并安全保留 `profiles/` 下的共享软链接。
- 支持 `--shared-home`（默认推荐 `~/.adaptive-voice`）让多宿主共用同一份模式、核心人物画像与实时状态。
- 支持给 Codex / Claude Code / Antigravity 注册独立轻量 Hook（SessionStart + 回合事件），
  严格匹配各自官方 JSON/protojson 协议，自动去重且保留已有第三方 Hook；
  若检测到该宿主已安装 AgentRelay 主 Hook，自动提示避免重复注册（可用 `--force-hook` 覆盖）。
- 支持 `--init-mode`、`--import-profile`、`--doctor` 一键体检与 `--uninstall` 安全卸载。
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent
HOOK_MARKER = "adaptive_voice_hook.py"
HOOK_TIMEOUT = 10
PUBLIC_FILES = (
    "SKILL.md",
    "README.md",
    "LICENSE",
    "assets/profile-template.md",
    "commands/adaptive-voice.md",
    "hooks/adaptive_voice_hook.py",
    "hooks/adaptive_memory_hook.py",
    "references/agent-protocol.md",
    "references/modes.md",
    "references/profile-memory.md",
    "scripts/profile_memory.py",
    "scripts/voice_mode.py",
    "scripts/symbol_protocol.py",
    "scripts/memory_engine.py",
    "scripts/neural_portrait.py",
    "scripts/code_audit_store.py",
    "scripts/automation_store.py",
    "scripts/behavior_collector.py",
    "scripts/memory_queue_daemon.py",
    "scripts/memory_cli.py",
    "scripts/memory_web_server.py",
    "scripts/memory_web_ui.py",
    "scripts/memory_installer.py",
    "profiles/agents/codex.example.md",
)


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def target_homes(overrides: dict[str, Path] | None = None) -> dict[str, dict[str, Path | None]]:
    home = Path.home()
    ov = overrides or {}
    codex = ov.get("codex") or Path(os.environ.get("CODEX_HOME", str(home / ".codex"))).expanduser()
    claude = ov.get("claude") or Path(os.environ.get("CLAUDE_HOME", str(home / ".claude"))).expanduser()
    agy = ov.get("antigravity") or Path(os.environ.get("ANTIGRAVITY_HOME", str(home / ".gemini" / "config"))).expanduser()
    agy_skills = ov.get("antigravity_skills") or (agy / "skills")
    return {
        "codex": {
            "home": codex,
            "skill_dir": codex / "skills" / "adaptive-voice",
            "command_file": codex / "prompts" / "adaptive-voice.md",
            "hook_config": codex / "hooks.json",
        },
        "claude": {
            "home": claude,
            "skill_dir": claude / "skills" / "adaptive-voice",
            "command_file": claude / "commands" / "adaptive-voice.md",
            "hook_config": claude / "settings.json",
        },
        "antigravity": {
            "home": agy,
            "skill_dir": agy_skills / "adaptive-voice",
            "command_file": None,
            "hook_config": agy / "hooks.json",
        },
    }


def detect_installed_targets(overrides: dict[str, Path] | None = None) -> list[str]:
    found: list[str] = []
    for tid, paths in target_homes(overrides).items():
        base = paths["home"]
        if base is not None and base.exists():
            found.append(tid)
    return found or ["codex"]


def _format_hook_command(
    python_executable: str,
    hook_script: Path,
    target: str,
    *,
    event: str = "",
    shared_home: Path | None = None,
    platform_name: str | None = None,
) -> str:
    argv = [python_executable, "-X", "utf8", str(hook_script), "--target", target]
    if event:
        argv.extend(["--event", event])
    if shared_home is not None:
        argv.extend(["--home", str(shared_home)])
    is_windows = (platform_name == "nt") if platform_name is not None else (os.name == "nt")
    if is_windows and target == "codex":
        quoted = " ".join("'" + part.replace("'", "''") + "'" for part in argv)
        return f"& {quoted}"
    if is_windows:
        # Windows cmd.exe: avoid parenthesized else-blocks that break when paths contain ')'
        raw = subprocess.list2cmdline(argv)
        return f'if exist "{hook_script}" {raw}'
    quoted = " ".join(shlex.quote(part) for part in argv)
    fallback = "printf '{}\\n'" if target == "antigravity" else ":"
    return f'if [ -f {shlex.quote(str(hook_script))} ]; then exec {quoted}; else {fallback}; fi'


def _has_agentrelay_hook(config_path: Path) -> bool:
    if not config_path.is_file():
        return False
    try:
        text = config_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "agent_relay_hook.py" in text or "agentrelay_hook_shim.py" in text


def _is_blank_profile(path: Path) -> bool:
    if not path.is_file():
        return True
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return True
    return (not text.strip()) or ("当前没有记录用户画像" in text) or ("空白模板" in text)


def install_skill_files(
    skill_dir: Path,
    command_file: Path | None,
    *,
    shared_home: Path | None = None,
    import_profile: Path | None = None,
    overwrite_profile: bool = False,
) -> dict[str, Any]:
    """Copy public skill files while strictly preserving user profiles and symlinks."""
    copied = 0
    for rel in PUBLIC_FILES:
        src = REPO_ROOT / rel
        if not src.is_file():
            continue
        dst = skill_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1

    # 绝不覆盖用户已有的 default.md（包含普通文件或用户自建的软链接）
    profile_root = (shared_home / "profiles") if shared_home is not None else (skill_dir / "profiles")
    default_profile = profile_root / "default.md"
    imported = False
    if import_profile is not None and import_profile.is_file():
        if overwrite_profile or (not default_profile.is_symlink() and _is_blank_profile(default_profile)):
            default_profile.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(import_profile, default_profile)
            imported = True

    if not default_profile.exists() and not default_profile.is_symlink():
        default_profile.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / "profiles" / "default.md", default_profile)
    (profile_root / "agents").mkdir(parents=True, exist_ok=True)

    # 同时确保 skill 本地 profiles/default.md 在未用共享目录或不存在时也初始化一份空模板
    local_default = skill_dir / "profiles" / "default.md"
    if not local_default.exists() and not local_default.is_symlink():
        local_default.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / "profiles" / "default.md", local_default)

    if command_file is not None:
        command_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / "commands" / "adaptive-voice.md", command_file)

    return {
        "copied": copied,
        "skill_dir": str(skill_dir),
        "profile_root": str(profile_root),
        "imported_profile": imported,
    }


def _dedupe_standard_hooks(entries: list[Any], command: str) -> list[Any]:
    kept: list[Any] = []
    inserted = False
    for entry in entries:
        if not isinstance(entry, dict):
            kept.append(entry)
            continue
        hooks = entry.get("hooks")
        if not isinstance(hooks, list):
            kept.append(entry)
            continue
        is_av = any(isinstance(h, dict) and HOOK_MARKER in str(h.get("command") or "") for h in hooks)
        if not is_av:
            kept.append(entry)
            continue
        if not inserted:
            kept.append({"hooks": [{"type": "command", "command": command, "timeout": HOOK_TIMEOUT}]})
            inserted = True
    if not inserted:
        kept.append({"hooks": [{"type": "command", "command": command, "timeout": HOOK_TIMEOUT}]})
    return kept


def register_hook(
    target: str,
    config_path: Path,
    hook_script: Path,
    *,
    python_executable: str = "",
    shared_home: Path | None = None,
    force_hook: bool = False,
) -> dict[str, Any]:
    if not force_hook and _has_agentrelay_hook(config_path):
        return {
            "registered": False,
            "skipped": True,
            "reason": "检测到该宿主已安装 AgentRelay 主 Hook（已内置语音风格注入），已跳过独立 Hook 避免重复注入；如需强制注册请加 --force-hook。",
        }
    py = python_executable or sys.executable
    data = _load_json(config_path)

    if target == "antigravity":
        # Antigravity official hooks.json schema: named hook -> event name -> list of command handlers (timeout in seconds)
        cmd_start = _format_hook_command(py, hook_script, target, event="SessionStart", shared_home=shared_home)
        cmd_turn = _format_hook_command(py, hook_script, target, event="PreInvocation", shared_home=shared_home)
        data["adaptive-voice"] = {
            "SessionStart": [
                {"type": "command", "command": cmd_start, "timeout": HOOK_TIMEOUT},
            ],
            "PreInvocation": [
                {"type": "command", "command": cmd_turn, "timeout": HOOK_TIMEOUT},
            ],
        }
        _atomic_write_json(config_path, data)
        return {
            "registered": True,
            "skipped": False,
            "config": str(config_path),
            "events": ["SessionStart", "PreInvocation"],
        }

    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
        data["hooks"] = hooks
    for ev in ("SessionStart", "UserPromptSubmit"):
        cmd = _format_hook_command(py, hook_script, target, event=ev, shared_home=shared_home)
        existing = hooks.get(ev)
        entries = existing if isinstance(existing, list) else []
        hooks[ev] = _dedupe_standard_hooks(entries, cmd)
    _atomic_write_json(config_path, data)
    return {
        "registered": True,
        "skipped": False,
        "config": str(config_path),
        "events": ["SessionStart", "UserPromptSubmit"],
    }


def unregister_hook(target: str, config_path: Path) -> bool:
    if not config_path.is_file():
        return False
    data = _load_json(config_path)
    changed = False
    if target == "antigravity":
        if "adaptive-voice" in data:
            del data["adaptive-voice"]
            changed = True
    else:
        hooks = data.get("hooks")
        if isinstance(hooks, dict):
            for ev in ("SessionStart", "UserPromptSubmit"):
                if isinstance(hooks.get(ev), list):
                    before = len(hooks[ev])
                    hooks[ev] = [
                        entry for entry in hooks[ev]
                        if not (
                            isinstance(entry, dict)
                            and isinstance(entry.get("hooks"), list)
                            and any(isinstance(h, dict) and HOOK_MARKER in str(h.get("command") or "") for h in entry["hooks"])
                        )
                    ]
                    if len(hooks[ev]) != before:
                        changed = True
    if changed:
        _atomic_write_json(config_path, data)
    return changed


def _extract_injected_text(target: str, parsed: dict[str, Any]) -> str:
    if target == "antigravity":
        steps = parsed.get("injectSteps")
        if isinstance(steps, list) and steps:
            first = steps[0]
            if isinstance(first, dict) and isinstance(first.get("systemMessage"), dict):
                return str(first["systemMessage"].get("systemMessage") or "")
        return ""
    return str((parsed.get("hookSpecificOutput") or {}).get("additionalContext") or "")


def verify_hook(
    target: str,
    hook_script: Path,
    *,
    python_executable: str = "",
    shared_home: Path | None = None,
) -> tuple[bool, str]:
    py = python_executable or sys.executable
    cmd = [py, "-X", "utf8", str(hook_script), "--target", target]
    if shared_home is not None:
        cmd.extend(["--home", str(shared_home)])
    if target == "antigravity":
        payload = {"hookEventName": "PreInvocation", "invocationNum": 0, "lastUserInput": "/adaptive-voice"}
    else:
        payload = {"hook_event_name": "UserPromptSubmit", "prompt": "/adaptive-voice"}
    env = {**os.environ, "ADAPTIVE_VOICE_FORCE_HOOK": "1", "PYTHONUTF8": "1"}
    res = subprocess.run(
        cmd,
        input=json.dumps(payload, ensure_ascii=False),
        text=True, encoding="utf-8", errors="replace",
        capture_output=True, timeout=10, check=False, env=env,
    )
    if res.returncode != 0:
        return False, f"Hook 退出码 {res.returncode}: {res.stderr.strip()}"
    try:
        parsed = json.loads(res.stdout) if res.stdout.strip() else {}
    except json.JSONDecodeError as exc:
        return False, f"Hook 输出不是合法 JSON: {exc}"
    if target == "antigravity":
        # Guard against unknown top-level keys that break Antigravity protojson parser
        bad_keys = set(parsed.keys()) - {"injectSteps", "terminationBehavior"}
        if bad_keys:
            return False, f"Antigravity 输出包含非法顶层字段：{sorted(bad_keys)}"
    ctx = _extract_injected_text(target, parsed)
    ok = "当前输出风格" in ctx
    return ok, ("Hook 协议干跑验证通过" if ok else f"Hook 输出未包含预期风格状态：{res.stdout[:200]}")


def run_doctor(targets: list[str], shared_home: Path | None = None) -> int:
    """Cross-platform diagnostic check for macOS / Linux / Windows."""
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import voice_mode  # noqa: E402

    print(f"=== Adaptive Voice Doctor ({platform.system()} {platform.release()} / Python {platform.python_version()}) ===")
    mode_home = shared_home
    cur_mode = voice_mode.current_mode(mode_home)
    p_root = voice_mode.profile_root(mode_home)
    p_text = voice_mode.profile_text(mode_home)
    state_block = voice_mode.live_state_block(mode_home)
    print(f"共享目录  : {shared_home or '(各宿主独立目录)'}")
    print(f"当前模式  : {cur_mode}（{voice_mode.LABELS.get(cur_mode, cur_mode)}）")
    print(f"画像目录  : {p_root}")
    print(f"核心画像  : {'已配置 (' + str(len(p_text)) + ' 字)' if p_text else '空模板（尚未填写）'}")
    print(f"实时状态  : {'有效期内有记录' if state_block else '无有效期记录'}")

    homes = target_homes()
    all_ok = True
    for target in targets:
        if target not in homes:
            continue
        meta = homes[target]
        skill_dir = meta["skill_dir"]
        cfg = meta["hook_config"]
        assert skill_dir is not None and cfg is not None
        hook_script = skill_dir / "hooks" / "adaptive_voice_hook.py"
        installed = hook_script.is_file()
        cfg_data = _load_json(cfg)
        if target == "antigravity":
            av_block = cfg_data.get("adaptive-voice")
            hook_registered = isinstance(av_block, dict) and "PreInvocation" in av_block
        else:
            hooks = cfg_data.get("hooks") if isinstance(cfg_data.get("hooks"), dict) else {}
            hook_registered = any(
                HOOK_MARKER in json.dumps(hooks.get(ev, []), ensure_ascii=False)
                for ev in ("SessionStart", "UserPromptSubmit")
            )
        has_ar = _has_agentrelay_hook(cfg)
        verify_msg = "未安装"
        if installed:
            ok, detail = verify_hook(target, hook_script, shared_home=shared_home)
            verify_msg = f"{'通过' if ok else '失败'} ({detail})"
            if not ok:
                all_ok = False
        print(
            f"[{target}] skill={'已装' if installed else '未装'} | "
            f"hook={'已挂载' if hook_registered else ('AgentRelay接管' if has_ar else '未挂载')} | "
            f"自检={verify_msg}"
        )
    return 0 if all_ok else 1


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Adaptive Voice 独立跨平台安装、初始化与体检工具")
    parser.add_argument(
        "--targets",
        default="",
        help="逗号分隔的目标宿主：codex,claude,antigravity（留空自动检测）",
    )
    parser.add_argument(
        "--shared-home",
        default="",
        help="可选：让所有宿主共用同一份模式、核心画像与实时状态（推荐 ~/.adaptive-voice）",
    )
    parser.add_argument(
        "--init-mode",
        choices=("", "normal", "eli5", "expert", "adaptive"),
        default="",
        help="可选：初始化完成后将模式设为指定值（例如 adaptive）",
    )
    parser.add_argument(
        "--import-profile",
        default="",
        help="可选：从已有 Markdown 画像路径导入（默认仅当目标为空白模板时导入，不覆盖已有画像）",
    )
    parser.add_argument("--overwrite-profile", action="store_true", help="配合 --import-profile 强制覆盖目标画像")
    parser.add_argument("--no-hook", action="store_true", help="仅复制 Skill 文件，不注册独立 Hook")
    parser.add_argument("--force-hook", action="store_true", help="即使检测到 AgentRelay 也强制注册独立 Hook")
    parser.add_argument("--uninstall", action="store_true", help="卸载已注册的独立 Hook（保留用户画像文件）")
    parser.add_argument("--verify", action="store_true", help="安装后执行 Hook 协议干跑校验")
    parser.add_argument("--doctor", action="store_true", help="执行跨平台健康体检，不修改任何文件")
    parser.add_argument("--memory", action="store_true", help="安装并启用独立神经网记忆与人物肖像系统（含异步队列守护与三事件 Hook）")
    parser.add_argument("--web", action="store_true", help="打开独立双栏 Web 管理控制台（人物肖像图谱 + 全局记忆中心）")
    parser.add_argument("--no-browser", action="store_true", help="配合 --web 不自动打开浏览器")
    parser.add_argument(
        "--uninstall-memory",
        choices=("pause_write", "remove", "purge_all"),
        default="",
        help="停用或卸载记忆系统：pause_write（停写只读）/ remove（移除插件）/ purge_all（彻底根除）",
    )
    parser.add_argument("--no-keep-read", action="store_true", help="配合 --uninstall-memory remove 同时清理读取 Hook 与规则块")
    args = parser.parse_args(argv)

    if args.uninstall_memory:
        sys.path.insert(0, str(REPO_ROOT))
        from scripts import memory_installer  # noqa: E402
        res = memory_installer.uninstall_memory_skill(args.uninstall_memory, keep_read=not args.no_keep_read)
        print(f"[记忆系统] {res['message']}")
        return 0

    if args.web and not args.memory:
        sys.path.insert(0, str(REPO_ROOT))
        from scripts import memory_web_server  # noqa: E402
        memory_web_server.run_web_console(open_browser=not args.no_browser)
        return 0

    targets = (
        [item.strip().lower() for item in args.targets.split(",") if item.strip()]
        if args.targets
        else detect_installed_targets()
    )
    shared_home = Path(args.shared_home).expanduser().resolve() if args.shared_home else None

    if args.doctor:
        return run_doctor(targets, shared_home=shared_home)

    import_profile = Path(args.import_profile).expanduser().resolve() if args.import_profile else None
    homes = target_homes()

    for target in targets:
        if target not in homes:
            print(f"[跳过] 不支持的宿主：{target}", file=sys.stderr)
            continue
        meta = homes[target]
        config_path = meta["hook_config"]
        assert config_path is not None
        if args.uninstall:
            removed = unregister_hook(target, config_path)
            print(f"[{target}] {'已移除独立 Hook' if removed else '未发现独立 Hook'}（用户画像文件已保留）")
            continue
        skill_dir = meta["skill_dir"]
        assert skill_dir is not None
        info = install_skill_files(
            skill_dir,
            meta["command_file"],
            shared_home=shared_home,
            import_profile=import_profile,
            overwrite_profile=args.overwrite_profile,
        )
        extra = "，已导入画像" if info.get("imported_profile") else ""
        print(f"[{target}] 已同步 {info['copied']} 个文件到 {info['skill_dir']}（已有画像已保护{extra}）")
        hook_script = skill_dir / "hooks" / "adaptive_voice_hook.py"
        if not args.no_hook:
            hook_res = register_hook(
                target, config_path, hook_script,
                shared_home=shared_home, force_hook=args.force_hook,
            )
            if hook_res.get("registered"):
                print(f"[{target}] 已注册独立 Hook（{', '.join(hook_res.get('events', []))}）：{hook_res['config']}")
            else:
                print(f"[{target}] {hook_res.get('reason')}")
        if args.verify:
            ok, detail = verify_hook(target, hook_script, shared_home=shared_home)
            print(f"[{target}] {'[正常]' if ok else '[失败]'} {detail}")
            if not ok:
                return 1

    if args.init_mode and not args.uninstall:
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        import voice_mode  # noqa: E402
        saved = voice_mode.set_mode(args.init_mode, shared_home)
        print(f"[初始化] 输出风格已设为 {saved['mode']}（目录：{shared_home or 'skill 本地'}）")

    if args.memory and not args.uninstall:
        sys.path.insert(0, str(REPO_ROOT))
        from scripts import memory_installer  # noqa: E402
        mem_res = memory_installer.install_memory_skill(targets=targets)
        print(f"[记忆系统] 已安装至 {mem_res['storage_dir']}，注册 Hook：{len(mem_res['hooks'])} 个宿主")
        if args.web:
            from scripts import memory_web_server  # noqa: E402
            memory_web_server.run_web_console(open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
