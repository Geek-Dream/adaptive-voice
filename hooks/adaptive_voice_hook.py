#!/usr/bin/env python3
"""Adaptive Voice 独立轻量 Hook（纯标准库，支持 macOS / Linux / Windows；适配 Codex / Claude Code / Antigravity）。

职责：
1. SessionStart：在 `adaptive`（或其他非 `normal`）模式下，开局自动注入 L1 核心人物画像
   （字段级继承合并）与 L2 有效期内实时状态快照，保证新会话第一句话就按用户画像生效。
2. UserPromptSubmit / PreInvocation(invocationNum == 0)：处理 `/adaptive-voice` 及明确自然语言
   风格切换，注入模式/画像约束与精简进化提示（含达标待确认候选 & 实时状态信号嗅探）。
3. 若检测到当前宿主已挂载 AgentRelay 主 Hook，默认静默让位避免重复注入；
   可通过环境变量 `ADAPTIVE_VOICE_FORCE_HOOK=1` 强制启用。
4. 任何异常均静默降级为安全空响应，绝不阻塞宿主对话。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import voice_mode  # noqa: E402

STATE_SIGNAL_RE = re.compile(
    r"(熬夜|失眠|睡不好|没睡好|困死|头疼|头痛|发烧|感冒|咳嗽|上火|胃疼|胃不舒服|拉肚子|过敏|"
    r"体检|吃药|生病|难受|眼睛干|眼累|腰疼|颈椎|焦虑|压力大|烦死|累死|心情|"
    r"忌口|不吃|爱吃|喜欢吃|讨厌|习惯|以后都|记住|别忘了|减肥|控糖|戒糖|运动|健身)"
)


def _configure_utf8_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _agentrelay_hook_active(target: str) -> bool:
    """Detect whether AgentRelay already manages voice injection for this host."""
    if os.environ.get("ADAPTIVE_VOICE_FORCE_HOOK", "").strip().lower() in {"1", "true", "yes", "on"}:
        return False
    if os.environ.get("AGENTRELAY_DISABLE_VOICE_YIELD", "").strip() == "1":
        return False
    home = Path.home()
    candidates = {
        "codex": Path(os.environ.get("CODEX_HOME", str(home / ".codex"))).expanduser() / "hooks.json",
        "claude": Path(os.environ.get("CLAUDE_HOME", str(home / ".claude"))).expanduser() / "settings.json",
        "antigravity": Path(os.environ.get("ANTIGRAVITY_HOME", str(home / ".gemini" / "config"))).expanduser() / "hooks.json",
    }
    config_path = candidates.get(target)
    if config_path is None or not config_path.is_file():
        return False
    try:
        text = config_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "agent_relay_hook.py" in text or "agentrelay_hook_shim.py" in text


def _extract_event_and_prompt(
    payload: dict,
    target: str,
    forced_event: str = "",
) -> tuple[str, str, bool]:
    """Return (normalized_event, prompt_text, should_skip)."""
    raw_event = str(
        forced_event
        or payload.get("hookEventName")
        or payload.get("hook_event_name")
        or payload.get("event")
        or payload.get("event_name")
        or payload.get("eventName")
        or ""
    ).strip()

    if raw_event == "SessionStart":
        return "SessionStart", "", False

    if target == "antigravity":
        if raw_event == "PreInvocation":
            if "invocationNum" in payload:
                try:
                    if int(payload["invocationNum"]) != 0:
                        return "PreInvocation", "", True
                except (TypeError, ValueError):
                    pass
            prompt = str(payload.get("prompt") or payload.get("lastUserInput") or "")
            return "PreInvocation", prompt, False
        if raw_event == "UserPromptSubmit":
            prompt = str(payload.get("prompt") or payload.get("lastUserInput") or "")
            return "PreInvocation", prompt, False
        return raw_event, str(payload.get("prompt") or ""), True

    prompt = str(
        payload.get("prompt")
        or payload.get("user_prompt")
        or payload.get("userPrompt")
        or payload.get("lastUserInput")
        or ""
    )
    if not raw_event:
        raw_event = "UserPromptSubmit"
    return raw_event, prompt, raw_event != "UserPromptSubmit"


def _format_output(
    target: str,
    event_name: str,
    context: str,
    system_message: str = "",
) -> str:
    if not context.strip():
        return "{}" if target == "antigravity" else ""
    if target == "antigravity":
        # Strict Antigravity protojson schema (no unknown top-level keys like additionalContext)
        payload: dict[str, object] = {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": context,
                    }
                }
            ]
        }
        if event_name == "PreInvocation":
            payload["terminationBehavior"] = ""
        return json.dumps(payload, ensure_ascii=False)

    hook_event = "SessionStart" if event_name == "SessionStart" else "UserPromptSubmit"
    output: dict[str, object] = {
        "hookSpecificOutput": {
            "hookEventName": hook_event,
            "additionalContext": context,
        }
    }
    if system_message.strip():
        output["systemMessage"] = system_message.strip()
    return json.dumps(output, ensure_ascii=False)


def process_payload(
    raw_payload: str,
    *,
    target: str = "codex",
    home: Path | None = None,
    agent_id: str = "",
    forced_event: str = "",
) -> str:
    if _agentrelay_hook_active(target):
        return "{}" if target == "antigravity" else ""
    if raw_payload.strip():
        try:
            payload = json.loads(raw_payload)
        except json.JSONDecodeError:
            return "{}" if target == "antigravity" else ""
        if not isinstance(payload, dict):
            return "{}" if target == "antigravity" else ""
    else:
        if not forced_event:
            return "{}" if target == "antigravity" else ""
        payload = {}

    event_name, prompt, should_skip = _extract_event_and_prompt(payload, target, forced_event=forced_event)
    if should_skip:
        return "{}" if target == "antigravity" else ""

    effective_agent = agent_id or target
    resolved_home = home
    if resolved_home is None:
        env_home = os.environ.get("ADAPTIVE_VOICE_HOME", "").strip()
        if env_home:
            resolved_home = Path(env_home).expanduser()

    # SessionStart: inject active profile + live state once at session start
    if event_name == "SessionStart":
        mode = voice_mode.current_mode(home=resolved_home)
        if mode == "normal":
            return "{}" if target == "antigravity" else ""
        base = voice_mode.instruction(mode, home=resolved_home, agent_id=effective_agent)
        hint = voice_mode.learn_hint(mode, home=resolved_home, include_pending=True)
        context = "\n\n".join(part for part in (base, hint) if part)
        return _format_output(target, "SessionStart", context)

    # Turn-level (UserPromptSubmit / PreInvocation)
    try:
        request = voice_mode.parse_command(prompt)
    except ValueError as exc:
        msg = f"[Adaptive Voice] 模式未修改：{exc}"
        return _format_output(target, event_name, msg, system_message=msg)

    if request is not None:
        try:
            result = voice_mode.apply_command(request, home=resolved_home)
            mode = str(result.get("mode") or voice_mode.DEFAULT_MODE)
            message = str(result.get("message") or "").strip()
            extra = ""
            if request.get("action") == "set" and mode != "normal":
                extra = voice_mode.instruction(mode, home=resolved_home, agent_id=effective_agent)
            context = "\n\n".join(part for part in (message, extra) if part)
            return _format_output(target, event_name, context, system_message=message)
        except Exception as exc:
            msg = f"[Adaptive Voice] 模式未修改：{exc}"
            return _format_output(target, event_name, msg, system_message=msg)

    mode = voice_mode.current_mode(home=resolved_home)
    if mode == "normal":
        return "{}" if target == "antigravity" else ""
    base = voice_mode.instruction(mode, home=resolved_home, agent_id=effective_agent)
    hint = voice_mode.learn_hint(mode, home=resolved_home, include_pending=True)
    parts = [part for part in (base, hint) if part]
    if mode == "adaptive" and STATE_SIGNAL_RE.search(prompt):
        parts.append(
            "[Adaptive Voice · 状态信号提醒] 本条消息包含身体/作息/情绪或长期偏好线索："
            "短期状态请用 `state set` 覆盖更新（到期自动失效），长期稳定偏好请用 `learn note` 记录候选。"
        )
    context = "\n\n".join(parts)
    return _format_output(target, event_name, context)


def main(argv: list[str] | None = None) -> int:
    _configure_utf8_stdio()
    parser = argparse.ArgumentParser(description="Adaptive Voice 独立跨平台 Hook")
    parser.add_argument(
        "--target",
        choices=("codex", "claude", "antigravity"),
        default="codex",
        help="宿主协议类型",
    )
    parser.add_argument(
        "--event",
        choices=("", "SessionStart", "PreInvocation", "UserPromptSubmit"),
        default="",
        help="可选：显式指定 Hook 事件名",
    )
    parser.add_argument("--home", default="", help="可选：覆盖模式与画像根目录")
    parser.add_argument("--agent-id", default="", help="可选：显式指定 Agent 专属画像 ID")
    args = parser.parse_args(argv)
    home = Path(args.home).expanduser() if args.home else None
    try:
        raw = sys.stdin.read()
        output = process_payload(
            raw,
            target=args.target,
            home=home,
            agent_id=args.agent_id,
            forced_event=args.event,
        )
        if output:
            sys.stdout.write(output.rstrip() + "\n")
            sys.stdout.flush()
    except Exception:
        if args.target == "antigravity":
            sys.stdout.write("{}\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
