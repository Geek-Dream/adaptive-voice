#!/usr/bin/env python3
"""记忆写入状态符号协议（支持自定义 Emoji、单项部分降级与全局 [...] 特殊符号兜底）。"""
from __future__ import annotations

import os
import sys
from typing import Any, Mapping

# 默认使用王先森定义的符号体系
DEFAULT_EMOJI_MAP: dict[str, str] = {
    "explicit_write": "⚡",   # 主动告知写入
    "passive_add": "✨",      # 被动/普通新增
    "update": "🌧︎",          # 更新（修改+扩展）
    "reinforce": "🫯",       # 加强（重复+强化）
    "sensitive": "🔒",        # 敏感信息
    "anomaly": "🚨",          # 异常（冲突/可疑/失败告警）
    "batch": "📦",            # 大量（批量）
}

# 跨终端高兼容 Emoji 兜底（当系统或终端不支持新 Unicode 字形时使用）
SAFE_EMOJI_MAP: dict[str, str] = {
    "explicit_write": "⚡",
    "passive_add": "✨",
    "update": "🔄",
    "reinforce": "🔥",
    "sensitive": "🔒",
    "anomaly": "🚨",
    "batch": "📦",
}

# 纯文本特殊符号兜底（全部用 [] 括起来，任何终端 100% 稳定显示）
BRACKET_FALLBACK_MAP: dict[str, str] = {
    "explicit_write": "[¤]",
    "passive_add": "[+]",
    "update": "[~]",
    "reinforce": "[^]",
    "sensitive": "[!]",
    "anomaly": "[X]",
    "batch": "[#]",
}

EVENT_LABELS: dict[str, str] = {
    "explicit_write": "写入记忆",
    "passive_add": "被动新增",
    "update": "更新记忆",
    "reinforce": "加强记忆",
    "sensitive": "敏感记忆",
    "anomaly": "异常/冲突",
    "batch": "批量记忆",
}

# 整个 adaptive-voice 系统所有必要动作的统一括号区分格式（符号[动作]），避免与普通聊天表情混淆
SYSTEM_ACTION_BADGES: dict[str, str] = {
    "memory_recall": "🧠[召回记忆]",
    "portrait_topology": "🕸️[更新肖像拓扑]",
    "autonomous_care": "🌿[情境关怀]",
    "code_lesson": "🛠️[代码错题]",
    "audit_record": "🧾[防背锅留痕]",
    "automation": "⏰[自动化任务]",
    "voice_style": "🎙️[切换风格]",
}

VALID_MODES = ("default", "partial_fallback", "bracket_all")


def normalize_symbol_config(raw: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """规范化符号协议配置。"""
    src = dict(raw or {})
    mode = str(src.get("mode") or "default").strip().lower()
    if mode not in VALID_MODES:
        mode = "default"

    custom_symbols: dict[str, str] = {}
    raw_custom = src.get("custom_symbols")
    if isinstance(raw_custom, Mapping):
        for k, v in raw_custom.items():
            key = str(k).strip()
            val = str(v).strip()
            if key in DEFAULT_EMOJI_MAP and val:
                custom_symbols[key] = val

    fallback_keys: list[str] = []
    raw_fb = src.get("fallback_keys")
    if isinstance(raw_fb, list):
        for item in raw_fb:
            k = str(item).strip()
            if k in DEFAULT_EMOJI_MAP and k not in fallback_keys:
                fallback_keys.append(k)

    bracket_map = dict(BRACKET_FALLBACK_MAP)
    raw_brackets = src.get("bracket_symbols")
    if isinstance(raw_brackets, Mapping):
        for k, v in raw_brackets.items():
            key = str(k).strip()
            val = str(v).strip()
            if key in DEFAULT_EMOJI_MAP and val:
                if not (val.startswith("[") and val.endswith("]")):
                    val = f"[{val}]"
                bracket_map[key] = val

    return {
        "mode": mode,
        "custom_symbols": custom_symbols,
        "fallback_keys": fallback_keys,
        "bracket_symbols": bracket_map,
        "prefer_safe_emoji": bool(src.get("prefer_safe_emoji", False)),
        "show_passive_badge": bool(src.get("show_passive_badge", False)),
        "auto_detect_encoding": bool(src.get("auto_detect_encoding", True)),
    }


def _can_encode(symbol: str, encoding: str | None = None) -> bool:
    """检测当前输出编码是否能无损编码该符号。"""
    enc = encoding or getattr(sys.stdout, "encoding", None) or "utf-8"
    try:
        symbol.encode(enc)
        return True
    except (UnicodeEncodeError, LookupError):
        return False


def _terminal_requests_ascii() -> bool:
    """检查环境变量是否显式要求纯符号模式（不因非交互 Hook 子进程 TERM=dumb 误降级）。"""
    if os.environ.get("ADAPTIVE_MEMORY_BRACKET_ONLY", "").strip().lower() in {"1", "true", "yes"}:
        return True
    return False


def resolve_symbol(
    event_type: str,
    config: Mapping[str, Any] | None = None,
    *,
    force_fallback: bool = False,
    encoding: str | None = None,
) -> str:
    """根据配置与终端兼容性解析单个事件对应的展示符号。

    规则：
    1. 若配置为 `bracket_all` 或环境强制纯符号 -> 所有事件统一切换为 `[...]` 特殊符号；
    2. 若处于 `partial_fallback` 且该事件在 `fallback_keys` 中、或强制降级、或无法被终端编码 ->
       单项降级为 `[...]`（不影响其他可正常显示的 Emoji）；
    3. 否则返回自定义符号 / 安全兼容 Emoji / 默认 Emoji。
    """
    cfg = normalize_symbol_config(config)
    key = event_type if event_type in DEFAULT_EMOJI_MAP else "passive_add"
    bracket_sym = cfg["bracket_symbols"].get(key, BRACKET_FALLBACK_MAP[key])

    if cfg["mode"] == "bracket_all" or _terminal_requests_ascii():
        return bracket_sym

    if force_fallback:
        return bracket_sym

    if cfg["mode"] == "partial_fallback" and key in cfg["fallback_keys"]:
        return bracket_sym

    if key in cfg["custom_symbols"]:
        candidate = cfg["custom_symbols"][key]
    elif cfg["prefer_safe_emoji"]:
        candidate = SAFE_EMOJI_MAP[key]
    else:
        candidate = DEFAULT_EMOJI_MAP[key]

    if cfg["auto_detect_encoding"] and not _can_encode(candidate, encoding=encoding):
        # 单项编码失败时先尝试安全 Emoji，再降级到 [...] 括号特殊符号
        safe_candidate = SAFE_EMOJI_MAP[key]
        if safe_candidate != candidate and _can_encode(safe_candidate, encoding=encoding):
            return safe_candidate
        return bracket_sym

    return candidate


def resolve_all_symbols(
    config: Mapping[str, Any] | None = None,
    *,
    encoding: str | None = None,
) -> dict[str, dict[str, str]]:
    """返回全部 7 种事件类型的解析结果，供 Web 页面预览和协议注入使用。"""
    cfg = normalize_symbol_config(config)
    result: dict[str, dict[str, str]] = {}
    for key, label in EVENT_LABELS.items():
        result[key] = {
            "key": key,
            "label": label,
            "symbol": resolve_symbol(key, cfg, encoding=encoding),
            "default_emoji": DEFAULT_EMOJI_MAP[key],
            "safe_emoji": SAFE_EMOJI_MAP[key],
            "bracket": cfg["bracket_symbols"].get(key, BRACKET_FALLBACK_MAP[key]),
        }
    return result


def format_badge(
    event_type: str,
    text: str = "",
    config: Mapping[str, Any] | None = None,
    *,
    is_sensitive: bool = False,
    force_fallback: bool = False,
    encoding: str | None = None,
) -> str:
    """格式化一条带符号的回显徽章（统一为 `⚡[写入记忆]` 括号区分样式）；若涉及敏感信息，强制叠加敏感符号。"""
    sym = resolve_symbol(event_type, config, force_fallback=force_fallback, encoding=encoding)
    label = EVENT_LABELS.get(event_type, "记忆")
    prefix = sym
    if is_sensitive and event_type != "sensitive":
        sec_sym = resolve_symbol("sensitive", config, force_fallback=force_fallback, encoding=encoding)
        prefix = f"{sec_sym}{sym}"
    clean = str(text or "").strip()
    return f"{prefix}[{label}] {clean}" if clean else f"{prefix}[{label}]"
