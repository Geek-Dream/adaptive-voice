#!/usr/bin/env python3
"""核心便携记忆引擎（纯文件、零外部依赖）。

核心能力：
1. 完全兼容 `~/.local-assistant/core/memory_items.json` 现有数据结构与自定义路径指针。
2. 多 Agent 隔离来源 + 交叉验证纠错：先读本 Agent 记忆，再读全局已验证记忆，最后兜底读他人记忆；
   验证发现他人记忆错误时，绝不覆盖对方原文，而是修正自身记忆并在对方条目追加 `cross_notes` 与 `superseded_by`。
3. 轻量倒排索引 `memory_index.json` + 面向 Agent 优化的极简压缩按需召回（`<10ms`），省 Token。
4. 敏感信息自动识别与隐私分级（`public` / `private` / `sensitive`），对接符号协议。
5. 回收站、批量导入导出、多端规则块管理与审计修复。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Mapping

try:
    from scripts import symbol_protocol
except ImportError:
    import symbol_protocol  # type: ignore[no-redef]

LOCATION_POINTER = Path.home() / ".local-assistant" / "memory_location.json"
DEFAULT_MEMORY_DIR = Path.home() / ".local-assistant" / "core"

ITEMS_FILENAME = "memory_items.json"
TRASH_FILENAME = "memory_trash.json"
CONFIG_FILENAME = "memory_config.json"
INDEX_FILENAME = "memory_index.json"
PROJECTS_MD_FILENAME = "projects.md"
GUARDIAN_LOG_FILENAME = "guardian.log"
AGENTS_SUBDIR = "agents"

RULE_START = "<!-- ADAPTIVE_MEMORY_PROTOCOL_START -->"
RULE_END = "<!-- ADAPTIVE_MEMORY_PROTOCOL_END -->"
LEGACY_RULE_START = "<!-- AGENTRELAY_MEMORY_PROTOCOL_START -->"
LEGACY_RULE_END = "<!-- AGENTRELAY_MEMORY_PROTOCOL_END -->"

KNOWN_AGENTS = [
    {"id": "claude", "label": "Claude Code", "rel_path": ".claude/CLAUDE.md"},
    {"id": "codex", "label": "Codex", "rel_path": ".codex/AGENTS.md"},
    {"id": "antigravity", "label": "Antigravity", "rel_path": ".gemini/GEMINI.md"},
    {"id": "opencode", "label": "OpenCode", "rel_path": ".config/opencode/AGENTS.md"},
    {"id": "hermes", "label": "Hermes", "rel_path": ".hermes/AGENTS.md"},
    {"id": "kimi", "label": "Kimi CLI", "rel_path": ".kimi/AGENTS.md"},
]
KNOWN_AGENT_IDS = [a["id"] for a in KNOWN_AGENTS]
AGENT_LABELS = {a["id"]: a["label"] for a in KNOWN_AGENTS}
AGENT_LABELS["manual"] = "手动新增"

# 精准敏感凭据检测：仅匹配真实赋值/密钥格式/证件号，避免误杀讨论“token/密码概念”的普通技术文档
SENSITIVE_RE = re.compile(
    r"(sk-[a-zA-Z0-9]{16,}|ghp_[a-zA-Z0-9]{16,}|glpat-[a-zA-Z0-9\-_]{16,}|"
    r"Bearer\s+[A-Za-z0-9\-._~+/]{16,}=*|"
    r"eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|"
    r"(?:密码|口令|password|passwd|api[_-]?key|secret[_-]?key|access[_-]?token)\s*[:：=是为]\s*['\"]?[^\s，。,;；'\"`]{4,}|"
    r"(?:银行卡号?|卡号)\s*[:：=]?\s*\d{16,19}|"
    r"-----BEGIN\s+(?:RSA\s+|EC\s+|OPENSSH\s+)?PRIVATE\s+KEY-----)",
    re.IGNORECASE,
)
TOKEN_RE = re.compile(r"[a-zA-Z0-9_./:-]{2,}|[\u4e00-\u9fff]{2,}")

DEFAULT_CONFIG: dict[str, Any] = {
    "write_enabled": True,
    "read_enabled": True,
    "privacy_record_sensitive": False,
    "sensitive_mask_on_recall": False,
    "trash_retention_days": 30,
    "daemon_interval_sec": 1,
    "audit_interval_sec": 300,
    "auto_start_daemon": True,
    "auto_sync_on_save": True,
    "mandatory_hook_agents": ["claude", "codex"],
    "recall_top_k": 5,
    "decay_half_life_days": 14,
    "bugfix_half_life_days": 7,
    "auto_demote_after_days": 14,
    "cold_after_days": 30,
    "symbol_protocol": symbol_protocol.normalize_symbol_config(),
}


def _now() -> datetime:
    return datetime.now(timezone.utc).astimezone()


def _now_iso() -> str:
    return _now().isoformat(timespec="seconds")


def _parse_iso(val: str | None) -> datetime | None:
    if not val:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=_now().tzinfo)
        return dt
    except ValueError:
        return None


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _atomic_write_json(path: Path, payload: Any) -> None:
    _atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2) + "\n")


def is_expired(item: Mapping[str, Any], now: datetime | None = None) -> bool:
    exp = _parse_iso(item.get("expires_at"))
    if exp is None:
        return False
    return exp <= (now or _now())


def detect_sensitive(text: str) -> bool:
    return bool(SENSITIVE_RE.search(str(text or "")))


def mask_sensitive_text(text: str) -> str:
    """对高敏凭据做局部打码展示，保留前后缀便于核对。"""
    s = str(text or "")
    s = re.sub(r"(sk-[a-zA-Z0-9]{4})[a-zA-Z0-9]{8,}", r"\1***", s)
    s = re.sub(r"(Bearer\s+[A-Za-z0-9\-._~+/]{6})[A-Za-z0-9\-._~+/=]+", r"\1***", s, flags=re.IGNORECASE)
    s = re.sub(r"((?:密码|口令|password|passwd)\s*[:：=是为]\s*)([^\s，。,;；]{2,})", r"\1***", s, flags=re.IGNORECASE)
    return s


def get_storage_dir(base_dir: Path | None = None) -> Path:
    if base_dir is not None:
        return Path(base_dir).expanduser().resolve()
    env_dir = os.environ.get("ADAPTIVE_MEMORY_DIR", "").strip()
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    if LOCATION_POINTER.is_file():
        try:
            data = json.loads(LOCATION_POINTER.read_text(encoding="utf-8"))
            custom = str(data.get("storage_dir") or "").strip()
            if custom:
                return Path(custom).expanduser().resolve()
        except Exception:
            pass
    return DEFAULT_MEMORY_DIR


def memory_dir(base_dir: Path | None = None) -> Path:
    return get_storage_dir(base_dir)


def set_storage_dir(new_dir: str | Path, migrate: bool = True, reset_default: bool = False) -> dict[str, Any]:
    old_dir = get_storage_dir()
    target = DEFAULT_MEMORY_DIR if reset_default else Path(str(new_dir)).expanduser().resolve()
    target.mkdir(parents=True, exist_ok=True)
    migrated = 0
    if migrate and old_dir != target and old_dir.exists():
        for name in (
            ITEMS_FILENAME,
            TRASH_FILENAME,
            CONFIG_FILENAME,
            INDEX_FILENAME,
            PROJECTS_MD_FILENAME,
            GUARDIAN_LOG_FILENAME,
            "portrait_profile.json",
            "neural_graph.json",
            "code_lessons.jsonl",
            "audit_log.jsonl",
            "identity.md",
            "health_life.md",
            "live_state.md",
        ):
            src = old_dir / name
            if src.is_file():
                shutil.copy2(src, target / name)
                migrated += 1
        old_agents = old_dir / AGENTS_SUBDIR
        if old_agents.is_dir():
            dst_agents = target / AGENTS_SUBDIR
            dst_agents.mkdir(parents=True, exist_ok=True)
            for fp in old_agents.glob("*.md"):
                shutil.copy2(fp, dst_agents / fp.name)
    LOCATION_POINTER.parent.mkdir(parents=True, exist_ok=True)
    if reset_default:
        LOCATION_POINTER.unlink(missing_ok=True)
    else:
        _atomic_write_json(LOCATION_POINTER, {"storage_dir": str(target), "updated_at": _now_iso()})
    ensure_store(target)
    return {
        "old_dir": str(old_dir),
        "storage_dir": str(target),
        "migrated_files": migrated,
        "is_default": target == DEFAULT_MEMORY_DIR,
    }


def items_path(base_dir: Path | None = None) -> Path:
    return memory_dir(base_dir) / ITEMS_FILENAME


def trash_path(base_dir: Path | None = None) -> Path:
    return memory_dir(base_dir) / TRASH_FILENAME


def config_path(base_dir: Path | None = None) -> Path:
    return memory_dir(base_dir) / CONFIG_FILENAME


def index_path(base_dir: Path | None = None) -> Path:
    return memory_dir(base_dir) / INDEX_FILENAME


def projects_md_path(base_dir: Path | None = None) -> Path:
    return memory_dir(base_dir) / PROJECTS_MD_FILENAME


def guardian_log_path(base_dir: Path | None = None) -> Path:
    return memory_dir(base_dir) / GUARDIAN_LOG_FILENAME


def agent_md_path(agent_id: str, base_dir: Path | None = None) -> Path:
    return memory_dir(base_dir) / AGENTS_SUBDIR / f"{agent_id}.md"


def ensure_store(base_dir: Path | None = None) -> Path:
    root = memory_dir(base_dir)
    root.mkdir(parents=True, exist_ok=True)
    (root / AGENTS_SUBDIR).mkdir(parents=True, exist_ok=True)
    if not items_path(root).is_file():
        _atomic_write_json(items_path(root), [])
    if not trash_path(root).is_file():
        _atomic_write_json(trash_path(root), [])
    if not config_path(root).is_file():
        _atomic_write_json(config_path(root), DEFAULT_CONFIG)
    if not index_path(root).is_file():
        try:
            raw = json.loads(items_path(root).read_text(encoding="utf-8"))
            items = [_normalize_item(it) for it in raw if isinstance(it, dict)] if isinstance(raw, list) else []
        except Exception:
            items = []
        rebuild_index(items, root)
    return root


def load_config(base_dir: Path | None = None) -> dict[str, Any]:
    root = ensure_store(base_dir)
    cfg = dict(DEFAULT_CONFIG)
    try:
        raw = json.loads(config_path(root).read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            cfg.update(raw)
    except Exception:
        pass
    cfg["symbol_protocol"] = symbol_protocol.normalize_symbol_config(cfg.get("symbol_protocol"))
    cfg["storage_dir"] = str(root)
    cfg["is_default_dir"] = root == DEFAULT_MEMORY_DIR
    return cfg


def save_config(updates: Mapping[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    root = ensure_store(base_dir)
    cfg = load_config(root)
    for key in (
        "write_enabled",
        "read_enabled",
        "privacy_record_sensitive",
        "sensitive_mask_on_recall",
        "trash_retention_days",
        "daemon_interval_sec",
        "audit_interval_sec",
        "auto_start_daemon",
        "auto_sync_on_save",
        "mandatory_hook_agents",
        "recall_top_k",
    ):
        if key in updates:
            cfg[key] = updates[key]
    if "symbol_protocol" in updates:
        merged_sym = dict(cfg.get("symbol_protocol") or {})
        if isinstance(updates["symbol_protocol"], Mapping):
            merged_sym.update(updates["symbol_protocol"])
        cfg["symbol_protocol"] = symbol_protocol.normalize_symbol_config(merged_sym)
    to_save = {k: v for k, v in cfg.items() if k not in {"storage_dir", "is_default_dir"}}
    _atomic_write_json(config_path(root), to_save)
    return load_config(root)


def _normalize_item(raw: Mapping[str, Any], enabled_agents: list[str] | None = None) -> dict[str, Any]:
    now = _now_iso()
    title = str(raw.get("title") or "").strip() or "未命名记忆"
    content = str(raw.get("content") or "").strip()
    tags_raw = raw.get("tags") or []
    if isinstance(tags_raw, str):
        tags = [t.strip() for t in tags_raw.replace("，", ",").split(",") if t.strip()]
    elif isinstance(tags_raw, list):
        tags = [str(t).strip() for t in tags_raw if str(t).strip()]
    else:
        tags = []

    source_agent = str(raw.get("source_agent") or "manual").strip().lower() or "manual"
    if source_agent not in AGENT_LABELS:
        source_agent = "manual"

    raw_targets = raw.get("target_agents")
    if isinstance(raw_targets, list) and raw_targets:
        target_agents = [str(a).strip().lower() for a in raw_targets if str(a).strip().lower() in KNOWN_AGENT_IDS]
    elif isinstance(raw_targets, list) and len(raw_targets) == 0 and "target_agents" in raw:
        target_agents = []
    else:
        target_agents = list(enabled_agents) if enabled_agents else list(KNOWN_AGENT_IDS)

    raw_pri = raw.get("agent_priorities")
    priorities: dict[str, str] = {}
    if isinstance(raw_pri, dict):
        for aid, lvl in raw_pri.items():
            k = str(aid).strip().lower()
            v = str(lvl).strip().lower()
            if k in KNOWN_AGENT_IDS and v in {"high", "low"}:
                priorities[k] = v
    for aid in target_agents:
        priorities.setdefault(aid, "high")

    exp_raw = str(raw.get("expires_at") or "").strip()
    expires_at = exp_raw if _parse_iso(exp_raw) else None

    is_sens = detect_sensitive(f"{title}\n{content}")
    privacy_level = str(raw.get("privacy_level") or "").strip().lower()
    if privacy_level not in {"public", "private", "sensitive"}:
        privacy_level = "sensitive" if is_sens else "public"
    elif is_sens:
        privacy_level = "sensitive"

    ver_status = str(raw.get("verification_status") or "unverified").strip().lower()
    if ver_status not in {"unverified", "verified", "disputed", "deprecated"}:
        ver_status = "unverified"

    verified_by = raw.get("verified_by") if isinstance(raw.get("verified_by"), list) else []
    cross_notes = raw.get("cross_notes") if isinstance(raw.get("cross_notes"), list) else []
    scope_paths_raw = raw.get("scope_paths") or []
    if isinstance(scope_paths_raw, str):
        scope_paths = [p.strip() for p in scope_paths_raw.split(",") if p.strip()]
    elif isinstance(scope_paths_raw, list):
        scope_paths = [str(p).strip() for p in scope_paths_raw if str(p).strip()]
    else:
        scope_paths = []

    entities_raw = raw.get("entities") or []
    entities = [str(e).strip() for e in entities_raw if str(e).strip()] if isinstance(entities_raw, list) else []

    try:
        reinforce_count = max(1, int(raw.get("reinforce_count") or 1))
    except (TypeError, ValueError):
        reinforce_count = 1

    try:
        recall_count = max(0, int(raw.get("recall_count") or 0))
    except (TypeError, ValueError):
        recall_count = 0

    last_recalled_raw = str(raw.get("last_recalled_at") or "").strip()
    last_recalled_at = last_recalled_raw if _parse_iso(last_recalled_raw) else None

    heat_tier = str(raw.get("heat_tier") or "hot").strip().lower()
    if heat_tier not in {"hot", "warm", "cold"}:
        heat_tier = "hot"

    return {
        "id": str(raw.get("id") or f"mem_{uuid.uuid4().hex[:10]}"),
        "title": title,
        "category": str(raw.get("category") or "general").strip() or "general",
        "tags": tags,
        "content": content,
        "enabled": bool(raw.get("enabled", True)),
        "source_agent": source_agent,
        "target_agents": target_agents,
        "agent_priorities": priorities,
        "global_pinned": bool(raw.get("global_pinned", False)),
        "expires_at": expires_at,
        "privacy_level": privacy_level,
        "verification_status": ver_status,
        "verified_by": verified_by,
        "cross_notes": cross_notes,
        "superseded_by": str(raw.get("superseded_by") or "").strip() or None,
        "reinforce_count": reinforce_count,
        "recall_count": recall_count,
        "last_recalled_at": last_recalled_at,
        "heat_tier": heat_tier,
        "scope_paths": scope_paths,
        "entities": entities,
        "write_origin": str(raw.get("write_origin") or "explicit_write"),
        "created_at": str(raw.get("created_at") or now),
        "updated_at": str(raw.get("updated_at") or now),
    }


def compute_memory_heat(
    item: Mapping[str, Any],
    *,
    now: datetime | None = None,
    cfg: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """遗忘曲线热度计算：结合最后使用/更新时间、类别半衰期与使用次数，输出衰减系数与冷热等级。"""
    cur = now or _now()
    conf = cfg or DEFAULT_CONFIG
    cat = str(item.get("category") or "general").strip().lower()
    is_bugfix = cat in {"bugfix", "incident", "debug"} or "禅道#" in str(item.get("title") or "") or "已修" in str(item.get("title") or "")

    half_life = float(conf.get("bugfix_half_life_days" if is_bugfix else "decay_half_life_days") or (7 if is_bugfix else 14))
    half_life = max(1.0, half_life)
    cold_days = float(conf.get("cold_after_days") or 30)
    if is_bugfix:
        cold_days = min(cold_days, 14.0)
    demote_days = float(conf.get("auto_demote_after_days") or 14)
    if is_bugfix:
        demote_days = min(demote_days, 7.0)

    # 基准活跃时间 = max(last_recalled_at, updated_at, created_at)
    dts = [dt for dt in (_parse_iso(item.get("last_recalled_at")), _parse_iso(item.get("updated_at")), _parse_iso(item.get("created_at"))) if dt is not None]
    last_active = max(dts) if dts else cur
    age_days = max(0.0, (cur - last_active).total_seconds() / 86400.0)

    # 指数遗忘曲线：0.5 ** (age_days / half_life)，并按强化/历史使用次数给予轻微抗遗忘加成
    raw_decay = 0.5 ** (age_days / half_life)
    usage_bonus = min(0.25, 0.03 * int(item.get("recall_count") or 0) + 0.04 * max(0, int(item.get("reinforce_count") or 1) - 1))
    decay_factor = round(min(1.0, max(0.08, raw_decay + usage_bonus * raw_decay)), 3)

    if item.get("global_pinned"):
        tier = "hot"
        decay_factor = max(0.85, decay_factor)
    elif age_days >= cold_days or decay_factor < 0.22:
        tier = "cold"
    elif age_days >= demote_days or decay_factor < 0.62:
        tier = "warm"
    else:
        tier = "hot"

    return {
        "heat_tier": tier,
        "decay_factor": decay_factor,
        "age_days": round(age_days, 1),
        "is_bugfix": is_bugfix,
        "should_demote": (not bool(item.get("global_pinned"))) and age_days >= demote_days,
    }


def load_items(base_dir: Path | None = None) -> list[dict[str, Any]]:
    root = ensure_store(base_dir)
    try:
        raw = json.loads(items_path(root).read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        return [_normalize_item(it) for it in raw if isinstance(it, dict)]
    except Exception:
        return []


def load_trash(base_dir: Path | None = None) -> list[dict[str, Any]]:
    root = ensure_store(base_dir)
    try:
        raw = json.loads(trash_path(root).read_text(encoding="utf-8"))
        return [it for it in raw if isinstance(it, dict)] if isinstance(raw, list) else []
    except Exception:
        return []


def _extract_tokens(text: str) -> set[str]:
    low = str(text or "").lower()
    raw_tokens = TOKEN_RE.findall(low)
    out: set[str] = set()
    for tok in raw_tokens:
        if len(tok) <= 24:
            out.add(tok)
        # 对中文长词同时切出 2-gram，提高中文查询命中率
        if re.match(r"^[\u4e00-\u9fff]{3,}$", tok):
            for i in range(len(tok) - 1):
                out.add(tok[i : i + 2])
    return out


def rebuild_index(items: list[dict[str, Any]], base_dir: Path | None = None) -> dict[str, Any]:
    """构建轻量倒排索引 `memory_index.json`，用于 Hook `<10ms` 极速按需召回。"""
    root = memory_dir(base_dir)
    token_map: dict[str, list[str]] = {}
    agent_map: dict[str, list[str]] = {}
    path_map: dict[str, list[str]] = {}
    compact_meta: dict[str, dict[str, Any]] = {}

    for it in items:
        if not it.get("enabled", True):
            continue
        iid = it["id"]
        src = it.get("source_agent") or "manual"
        agent_map.setdefault(src, []).append(iid)
        for p in it.get("scope_paths") or []:
            norm_p = p.rstrip("/").lower()
            if norm_p:
                path_map.setdefault(norm_p, []).append(iid)
        blob = " ".join(
            [
                it.get("title", ""),
                it.get("category", ""),
                " ".join(it.get("tags") or []),
                " ".join(it.get("entities") or []),
                it.get("content", "")[:500],
            ]
        )
        for tok in _extract_tokens(blob):
            lst = token_map.setdefault(tok, [])
            if len(lst) < 200:
                lst.append(iid)
        compact_meta[iid] = {
            "t": it["title"][:80],
            "c": it["category"],
            "src": src,
            "st": it.get("verification_status", "unverified"),
            "pr": it.get("privacy_level", "public"),
            "rc": it.get("reinforce_count", 1),
            "pin": bool(it.get("global_pinned")),
            "exp": it.get("expires_at"),
            "upd": it.get("updated_at"),
        }

    idx = {
        "version": 2,
        "updated_at": _now_iso(),
        "item_count": len(compact_meta),
        "tokens": token_map,
        "by_agent": agent_map,
        "by_path": path_map,
        "meta": compact_meta,
    }
    _atomic_write_json(index_path(root), idx)
    return idx


def _format_item_md(item: dict[str, Any], *, agent_id: str | None = None, expired: bool = False) -> str:
    tags = ", ".join(item.get("tags") or [])
    src_label = AGENT_LABELS.get(item.get("source_agent", "manual"), item.get("source_agent", "manual"))
    status_map = {
        "verified": "已验证",
        "disputed": "存疑(见备注)",
        "deprecated": "已废弃",
        "unverified": "待验证",
    }
    st = status_map.get(item.get("verification_status", "unverified"), "待验证")
    pri = "高优先"
    if agent_id:
        pri = "全局置顶" if item.get("global_pinned") else (
            "高优先" if (item.get("agent_priorities") or {}).get(agent_id) == "high" else "低优先"
        )
    prefix = "[已过期] " if expired else ""
    sec = "🔒 " if item.get("privacy_level") == "sensitive" else ""
    meta = f"来源:{src_label} | 状态:{st} | {pri} | 强化:{item.get('reinforce_count', 1)} | 更新:{item.get('updated_at', '')}"
    if tags:
        meta += f" | 标签:{tags}"
    lines = [f"### {prefix}{sec}{item['title']} (`{item['id']}`)", f"> {meta}", "", item.get("content", "")]
    notes = item.get("cross_notes") or []
    if notes:
        lines.append("")
        lines.append("**跨 Agent 校验备注（原文未篡改）**：")
        for n in notes[-5:]:
            ref = f" -> 参考 `{n.get('correct_item_id')}`" if n.get("correct_item_id") else ""
            lines.append(f"- [{n.get('at', '')}] `{n.get('agent', '?')}`({n.get('status', 'note')}): {n.get('note', '')}{ref}")
    lines.append("")
    return "\n".join(lines)


def _sync_markdown_views(items: list[dict[str, Any]], base_dir: Path | None = None) -> None:
    root = memory_dir(base_dir)
    now = _now()
    active_all = [it for it in items if it.get("enabled", True)]

    lines = [
        "# 全局便携记忆索引（自动生成，建议通过 Web 页面编辑）",
        f"> 最后同步：{_now_iso()} · 共 {len(active_all)} 条启用记忆",
        "",
    ]
    for it in active_all:
        lines.append(_format_item_md(it, expired=is_expired(it, now)))
    _atomic_write_text(projects_md_path(root), "\n".join(lines))

    for aid in KNOWN_AGENT_IDS:
        label = AGENT_LABELS[aid]
        high_items, low_items, exp_items = [], [], []
        for it in active_all:
            if not it.get("global_pinned") and aid not in (it.get("target_agents") or []):
                continue
            if is_expired(it, now):
                exp_items.append(it)
            elif it.get("global_pinned") or (it.get("agent_priorities") or {}).get(aid) == "high":
                high_items.append(it)
            else:
                low_items.append(it)

        alines = [
            f"# {label} 专属记忆视图",
            f"> 最后同步：{_now_iso()} · 高优先 {len(high_items)} 条 · 低优先 {len(low_items)} 条 · 过期 {len(exp_items)} 条",
            "",
        ]
        if high_items:
            alines.append("## 高优先 / 置顶记忆")
            alines.append("")
            for it in high_items:
                alines.append(_format_item_md(it, agent_id=aid))
        if low_items:
            alines.append("## 常规记忆（按需检索）")
            alines.append("")
            for it in low_items:
                alines.append(_format_item_md(it, agent_id=aid))
        if exp_items:
            alines.append("## 已过期记忆（仅供参考）")
            alines.append("")
            for it in exp_items:
                alines.append(_format_item_md(it, agent_id=aid, expired=True))
        _atomic_write_text(agent_md_path(aid, root), "\n".join(alines))


def save_items(items: list[dict[str, Any]], base_dir: Path | None = None) -> None:
    root = ensure_store(base_dir)
    norm = [_normalize_item(it) for it in items]
    _atomic_write_json(items_path(root), norm)
    rebuild_index(norm, root)
    cfg = load_config(root)
    if cfg.get("auto_sync_on_save", True):
        _sync_markdown_views(norm, root)


def save_trash(trash_items: list[dict[str, Any]], base_dir: Path | None = None) -> None:
    root = ensure_store(base_dir)
    _atomic_write_json(trash_path(root), trash_items)


def list_items(
    *,
    query: str = "",
    category: str = "",
    tag: str = "",
    agent: str = "",
    verification_status: str = "",
    privacy_level: str = "",
    enabled_only: bool = False,
    page: int = 1,
    page_size: int = 10,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    items = load_items(base_dir)
    now = _now()
    q = query.strip().lower()
    cat = category.strip().lower()
    tg = tag.strip().lower()
    ag = agent.strip().lower()
    vs = verification_status.strip().lower()
    pl = privacy_level.strip().lower()

    all_cats = sorted({it["category"] for it in items if it.get("category")})
    all_tags = sorted({t for it in items for t in (it.get("tags") or [])})

    filtered: list[dict[str, Any]] = []
    for it in items:
        if enabled_only and not it.get("enabled", True):
            continue
        if cat and it["category"].lower() != cat:
            continue
        if tg and not any(t.lower() == tg for t in (it.get("tags") or [])):
            continue
        if ag and ag not in (it.get("target_agents") or []) and it.get("source_agent") != ag and not it.get("global_pinned"):
            continue
        if vs and it.get("verification_status", "unverified") != vs:
            continue
        if pl and it.get("privacy_level", "public") != pl:
            continue
        if q:
            hay = " ".join([
                it["id"], it["title"], it["category"], it["content"],
                " ".join(it.get("tags") or []), " ".join(it.get("entities") or []),
            ]).lower()
            if q not in hay:
                continue
        row = dict(it)
        row["expired"] = is_expired(it, now)
        heat = compute_memory_heat(it, now=now)
        row["heat_tier"] = heat["heat_tier"]
        row["decay_factor"] = heat["decay_factor"]
        row["age_days"] = heat["age_days"]
        filtered.append(row)

    filtered.sort(key=lambda x: (not bool(x.get("global_pinned")), x.get("updated_at") or ""), reverse=False)
    filtered.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
    filtered.sort(key=lambda x: 0 if x.get("global_pinned") else 1)

    total = len(filtered)
    ps = max(1, min(100, int(page_size or 10)))
    total_pages = max(1, (total + ps - 1) // ps)
    p = max(1, min(total_pages, int(page or 1)))
    start = (p - 1) * ps

    return {
        "items": filtered[start : start + ps],
        "total": total,
        "page": p,
        "page_size": ps,
        "total_pages": total_pages,
        "categories": all_cats,
        "tags": all_tags,
    }


def upsert_item(payload: Mapping[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    """新增、更新或自动强化一条记忆，返回 `(item, event_type)` 的合并字典（含 `_event_type`）。"""
    root = ensure_store(base_dir)
    cfg = load_config(root)
    if not cfg.get("write_enabled", True) and not payload.get("_force_write"):
        raise PermissionError("当前记忆系统处于只读模式（已暂停写入）")

    items = load_items(root)
    now = _now_iso()
    item_id = str(payload.get("id") or "").strip()
    title = str(payload.get("title") or "").strip()
    content = str(payload.get("content") or "").strip()
    source_agent = str(payload.get("source_agent") or "manual").strip().lower()

    is_sens = detect_sensitive(f"{title}\n{content}") or str(payload.get("privacy_level") or "") == "sensitive"
    if is_sens and not cfg.get("privacy_record_sensitive", False) and not payload.get("allow_sensitive"):
        raise PermissionError("检测到敏感凭据，当前未开启敏感记忆写入开关")

    # 1. 按 ID 更新
    existing_idx = -1
    if item_id:
        for i, it in enumerate(items):
            if it["id"] == item_id:
                existing_idx = i
                break

    # 2. 同来源 + 同标题自动识别为「更新」或「加强」
    if existing_idx < 0 and title:
        for i, it in enumerate(items):
            if it["title"].strip().lower() == title.lower() and it.get("source_agent") == source_agent:
                existing_idx = i
                break

    event_type = str(payload.get("write_origin") or "explicit_write")
    if existing_idx >= 0:
        old = items[existing_idx]
        merged = dict(old)
        merged.update({k: v for k, v in payload.items() if not k.startswith("_") and v is not None})
        merged["id"] = old["id"]
        merged["created_at"] = old.get("created_at") or now
        merged["updated_at"] = now
        if content and content.strip() == old.get("content", "").strip():
            merged["reinforce_count"] = int(old.get("reinforce_count") or 1) + 1
            event_type = "reinforce"
        else:
            merged["reinforce_count"] = int(old.get("reinforce_count") or 1)
            if event_type not in {"reinforce", "anomaly"}:
                event_type = "update"
        new_item = _normalize_item(merged)
        items[existing_idx] = new_item
    else:
        data = dict(payload)
        data.setdefault("created_at", now)
        data["updated_at"] = now
        new_item = _normalize_item(data)
        items.insert(0, new_item)
        if event_type not in {"explicit_write", "passive_add", "batch"}:
            event_type = "explicit_write"

    if new_item.get("privacy_level") == "sensitive":
        new_item["write_origin"] = "sensitive"
    else:
        new_item["write_origin"] = event_type

    save_items(items, root)
    result = dict(new_item)
    result["_event_type"] = event_type
    result["_is_sensitive"] = new_item.get("privacy_level") == "sensitive"
    return result


def patch_item(item_id: str, patch: Mapping[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    root = ensure_store(base_dir)
    items = load_items(root)
    for i, it in enumerate(items):
        if it["id"] == item_id:
            merged = dict(it)
            merged.update({k: v for k, v in patch.items() if k not in {"id", "created_at"}})
            merged["updated_at"] = _now_iso()
            items[i] = _normalize_item(merged)
            save_items(items, root)
            return items[i]
    raise KeyError(f"未找到记忆条目：{item_id}")


def cross_verify_memory(
    *,
    acting_agent: str,
    verified_item_id: str | None = None,
    wrong_item_ids: list[str] | None = None,
    correct_title: str = "",
    correct_content: str = "",
    note: str = "",
    category: str = "general",
    tags: list[str] | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """多 Agent 交叉验证与纠错核心逻辑。

    规则（严格遵循王先森定义）：
    - 自己验证通过了某条正确信息（或别人记录的是对的、自己原本错了）：
      1. 在 `acting_agent` 自己名下更新/创建一条 `verification_status="verified"` 的正确记忆；
      2. 若 `verified_item_id` 指向别人那条正确记忆，给对方标记 `verified` + 强化次数 +1；
      3. 若 `wrong_item_ids` 包含别人名下的错误记忆：**绝不改写对方原文**，而是在对方条目追加
         `cross_notes`（说明可能错误 + 给出正确记忆 ID 与说明），并将其标记为 `disputed` + `superseded_by`；
         若 `wrong_item_ids` 属于 `acting_agent` 自己，则直接修正为正确内容或标记 `deprecated`。
    """
    root = ensure_store(base_dir)
    items = load_items(root)
    now = _now_iso()
    agent = str(acting_agent or "manual").strip().lower()
    by_id = {it["id"]: idx for idx, it in enumerate(items)}

    # 1. 如果指定了验证通过的他人条目，先取出其内容作为标准
    ref_item = items[by_id[verified_item_id]] if verified_item_id and verified_item_id in by_id else None
    final_title = correct_title.strip() or (ref_item["title"] if ref_item else "")
    final_content = correct_content.strip() or (ref_item["content"] if ref_item else "")
    if not final_title or not final_content:
        raise ValueError("交叉验证需要提供正确的标题和内容，或指向一个存在的 verified_item_id")

    # 2. 更新/强化被验证成功的源条目
    if ref_item is not None:
        r_idx = by_id[ref_item["id"]]
        vlist = list(ref_item.get("verified_by") or [])
        vlist.append({"agent": agent, "at": now, "note": note or "实测验证正确"})
        ref_item["verified_by"] = vlist[-20:]
        ref_item["verification_status"] = "verified"
        ref_item["reinforce_count"] = int(ref_item.get("reinforce_count") or 1) + 1
        ref_item["updated_at"] = now
        items[r_idx] = _normalize_item(ref_item)

    # 3. 更新或写入 acting_agent 自己的已验证条目
    own_item_id: str | None = None
    for idx, it in enumerate(items):
        if it.get("source_agent") == agent and it["title"].strip().lower() == final_title.lower():
            it["content"] = final_content
            it["verification_status"] = "verified"
            vlist = list(it.get("verified_by") or [])
            vlist.append({"agent": agent, "at": now, "note": note or "交叉验证修正为正确版本"})
            it["verified_by"] = vlist[-20:]
            it["reinforce_count"] = int(it.get("reinforce_count") or 1) + 1
            it["updated_at"] = now
            items[idx] = _normalize_item(it)
            own_item_id = items[idx]["id"]
            break

    if own_item_id is None:
        new_own = _normalize_item(
            {
                "title": final_title,
                "category": category or (ref_item["category"] if ref_item else "general"),
                "tags": tags if tags is not None else (ref_item.get("tags") if ref_item else []),
                "content": final_content,
                "source_agent": agent,
                "target_agents": list(KNOWN_AGENT_IDS),
                "verification_status": "verified",
                "verified_by": [{"agent": agent, "at": now, "note": note or "交叉验证通过"}],
                "reinforce_count": 2,
                "write_origin": "reinforce",
                "created_at": now,
                "updated_at": now,
            }
        )
        items.insert(0, new_own)
        own_item_id = new_own["id"]

    # 4. 处理错误条目：自己的修正/废弃；别人的不改原文，仅追加备注 + 标 disputed
    annotated_peers: list[str] = []
    updated_self: list[str] = []
    by_id = {it["id"]: idx for idx, it in enumerate(items)}
    for wid in wrong_item_ids or []:
        if wid not in by_id or wid == own_item_id:
            continue
        w_idx = by_id[wid]
        target = items[w_idx]
        if target.get("source_agent") == agent:
            target["content"] = final_content
            target["verification_status"] = "verified"
            target["updated_at"] = now
            items[w_idx] = _normalize_item(target)
            updated_self.append(wid)
        else:
            # 严禁篡改其他 Agent 的原文，只在后面追加备注与正确指向
            notes = list(target.get("cross_notes") or [])
            notes.append(
                {
                    "agent": agent,
                    "status": "disputed",
                    "note": note or f"经 {agent} 实测该记录可能有误，已验证正确内容见 `{own_item_id}`：{final_content[:120]}",
                    "correct_item_id": own_item_id,
                    "at": now,
                }
            )
            target["cross_notes"] = notes[-15:]
            target["verification_status"] = "disputed"
            target["superseded_by"] = own_item_id
            target["updated_at"] = now
            items[w_idx] = _normalize_item(target)
            annotated_peers.append(wid)

    save_items(items, root)
    return {
        "ok": True,
        "acting_agent": agent,
        "own_verified_id": own_item_id,
        "annotated_peer_ids": annotated_peers,
        "updated_self_ids": updated_self,
        "event_type": "reinforce" if not annotated_peers else "anomaly",
    }


def recall_for_agent(
    agent_id: str,
    query: str = "",
    *,
    cwd: str = "",
    top_k: int | None = None,
    base_dir: Path | None = None,
    now: datetime | None = None,
    touch_recalled: bool = True,
) -> dict[str, Any]:
    """面向 Agent 优化的 `<15ms` 纯文件按需召回（含遗忘曲线时间衰减 + 冷记忆强词唤醒 + 用到即回温）。

    优先级严格遵循：
    1. 相关性得分 × 遗忘曲线时间衰减系数（长期不用的旧 Bug 自动降权沉底）
    2. 冷记忆（cold）普通弱匹配不占位，仅强关键词匹配（match_score >= 4.5）才唤醒并立即回温
    3. 置顶规则（global_pinned）免于变冷，但不强行挤掉精准命中的新记忆（仅相关命中或空位补位）
    4. 层级优先级：本 Agent 自身 > 全局已验证 > 其他 Agent 兜底
    """
    root = ensure_store(base_dir)
    cfg = load_config(root)
    if not cfg.get("read_enabled", True):
        return {"items": [], "compact_text": "", "total_candidates": 0}

    limit = int(top_k or cfg.get("recall_top_k") or 5)
    aid = str(agent_id or "codex").strip().lower()
    items = load_items(root)
    cur = now or _now()

    q_tokens = _extract_tokens(query)
    cwd_norm = str(cwd or "").rstrip("/").lower()
    cwd_name = Path(cwd_norm).name if cwd_norm else ""

    scored: list[tuple[float, int, float, dict[str, Any]]] = []
    pinned_fallback: list[tuple[float, dict[str, Any]]] = []
    for it in items:
        if not it.get("enabled", True):
            continue
        if it.get("verification_status") == "deprecated":
            continue
        if is_expired(it, cur):
            continue
        if it.get("privacy_level") == "sensitive" and not cfg.get("privacy_record_sensitive", False):
            continue

        heat = compute_memory_heat(it, now=cur, cfg=cfg)
        heat_tier = heat["heat_tier"]
        decay = heat["decay_factor"]

        src = it.get("source_agent", "manual")
        ver = it.get("verification_status", "unverified")
        if src == aid:
            tier = 1
        elif ver == "verified" or it.get("global_pinned"):
            tier = 2
        else:
            tier = 3

        match_score = 0.0
        # 1. 目录/项目命中
        if cwd_norm:
            for sp in it.get("scope_paths") or []:
                sp_low = sp.rstrip("/").lower()
                if sp_low and (cwd_norm.startswith(sp_low) or sp_low.startswith(cwd_norm)):
                    match_score += 6.0
                    break
            if cwd_name and cwd_name in (it.get("title", "").lower() + " " + it.get("content", "").lower()):
                match_score += 3.5

        # 2. 词面与标签命中
        if q_tokens:
            title_toks = _extract_tokens(it.get("title", ""))
            tag_toks = _extract_tokens(" ".join(it.get("tags") or []) + " " + " ".join(it.get("entities") or []))
            body_toks = _extract_tokens(it.get("content", "")[:600])
            match_score += 3.0 * len(q_tokens & title_toks)
            match_score += 2.5 * len(q_tokens & tag_toks)
            match_score += 1.0 * len(q_tokens & body_toks)

        # 3. 冷记忆过滤：长期未用的冷记忆普通弱沾边不召回，只有强关键词匹配才唤醒
        if heat_tier == "cold" and match_score < 4.5:
            continue

        # 4. 未命中任何词/路径时：普通记忆跳过；置顶记忆进低权补位池（不挤掉精准命中的新记忆）
        if match_score <= 0:
            if it.get("global_pinned"):
                pinned_fallback.append((decay, it))
            continue

        # 5. 综合得分 = (相关性 + 权威加权) × 遗忘曲线时间衰减
        authority = 0.0
        if tier == 1:
            authority += 2.2
        elif tier == 2:
            authority += 1.2
        if ver == "verified":
            authority += 1.8
        elif ver == "disputed":
            authority -= 1.2
        if (it.get("agent_priorities") or {}).get(aid) == "low" and not it.get("global_pinned"):
            authority -= 0.8
        authority += min(1.8, 0.25 * max(0, int(it.get("reinforce_count") or 1) - 1))
        if it.get("global_pinned"):
            authority += 1.0

        final_score = (match_score + authority) * decay
        scored.append((final_score, tier, match_score, it))

    scored.sort(key=lambda x: (-x[0], x[1]))
    picked_pairs = [(ms, it) for _, _, ms, it in scored[:limit]]
    picked = [it for _, it in picked_pairs]

    # 如果精准命中的数量不足 limit，最多补 2 条置顶规则
    if len(picked) < limit and pinned_fallback:
        picked_ids = {it["id"] for it in picked}
        pinned_fallback.sort(key=lambda x: -x[0])
        added_pins = 0
        for _, pit in pinned_fallback:
            if pit["id"] not in picked_ids and len(picked) < limit and added_pins < 2:
                picked.append(pit)
                picked_ids.add(pit["id"])
                added_pins += 1

    # 用到即回温：仅对真实关键词/路径命中的条目更新 last_recalled_at 与 recall_count（轻量写 JSON，不重绘全部 md）
    if touch_recalled and picked_pairs:
        recalled_ids = {it["id"] for ms, it in picked_pairs if ms >= 2.5}
        if recalled_ids:
            now_iso = cur.isoformat(timespec="seconds")
            changed = False
            for it in items:
                if it["id"] in recalled_ids:
                    it["last_recalled_at"] = now_iso
                    it["recall_count"] = int(it.get("recall_count") or 0) + 1
                    it["heat_tier"] = "hot"
                    changed = True
            if changed:
                try:
                    _atomic_write_json(items_path(root), items)
                except OSError:
                    pass

    # 渲染成极简压缩行（面向 Agent 省 Token）
    sym_cfg = cfg.get("symbol_protocol")
    mask_sens = bool(cfg.get("sensitive_mask_on_recall", False))
    compact_lines: list[str] = []
    for it in picked:
        content_snip = re.sub(r"\s+", " ", it.get("content", "")).strip()
        if it.get("privacy_level") == "sensitive" and mask_sens:
            content_snip = mask_sensitive_text(content_snip)
        if len(content_snip) > 220:
            content_snip = content_snip[:217] + "..."
        sec_mark = (symbol_protocol.resolve_symbol("sensitive", sym_cfg) + " ") if it.get("privacy_level") == "sensitive" else ""
        st_tag = it.get("verification_status", "unverified")[0].upper()  # V/U/D
        note_hint = ""
        if it.get("verification_status") == "disputed" and it.get("cross_notes"):
            last_note = it["cross_notes"][-1]
            warn_sym = symbol_protocol.resolve_symbol("anomaly", sym_cfg)
            note_hint = f" {warn_sym}[存疑:{last_note.get('note', '')[:80]}]"
        compact_lines.append(
            f"- {sec_mark}[{it['id']}|{it['source_agent']}|{st_tag}|x{it.get('reinforce_count', 1)}] {it['title']}: {content_snip}{note_hint}"
        )

    return {
        "items": picked,
        "compact_text": "\n".join(compact_lines),
        "total_candidates": len(scored),
    }


def soft_delete_items(item_ids: list[str], base_dir: Path | None = None) -> int:
    root = ensure_store(base_dir)
    ids = {str(x).strip() for x in item_ids if str(x).strip()}
    if not ids:
        return 0
    items = load_items(root)
    trash = load_trash(root)
    kept: list[dict[str, Any]] = []
    moved = 0
    now = _now_iso()
    for it in items:
        if it["id"] in ids:
            t_it = dict(it)
            t_it["deleted_at"] = now
            trash.insert(0, t_it)
            moved += 1
        else:
            kept.append(it)
    if moved:
        save_items(kept, root)
        save_trash(trash, root)
    return moved


def restore_trash_items(item_ids: list[str], base_dir: Path | None = None) -> int:
    root = ensure_store(base_dir)
    ids = {str(x).strip() for x in item_ids if str(x).strip()}
    if not ids:
        return 0
    items = load_items(root)
    trash = load_trash(root)
    existing_ids = {it["id"] for it in items}
    rem_trash: list[dict[str, Any]] = []
    restored = 0
    for it in trash:
        if it.get("id") in ids:
            clean = dict(it)
            clean.pop("deleted_at", None)
            clean["updated_at"] = _now_iso()
            if clean["id"] not in existing_ids:
                items.insert(0, _normalize_item(clean))
            restored += 1
        else:
            rem_trash.append(it)
    if restored:
        save_items(items, root)
        save_trash(rem_trash, root)
    return restored


def purge_trash_items(item_ids: list[str] | None = None, base_dir: Path | None = None) -> int:
    root = ensure_store(base_dir)
    trash = load_trash(root)
    if item_ids is None:
        cnt = len(trash)
        save_trash([], root)
        return cnt
    ids = {str(x).strip() for x in item_ids if str(x).strip()}
    rem = [it for it in trash if it.get("id") not in ids]
    purged = len(trash) - len(rem)
    if purged:
        save_trash(rem, root)
    return purged


def cleanup_expired_trash(base_dir: Path | None = None) -> int:
    root = ensure_store(base_dir)
    cfg = load_config(root)
    days = max(1, int(cfg.get("trash_retention_days") or 30))
    cutoff = _now() - timedelta(days=days)
    trash = load_trash(root)
    kept = []
    purged = 0
    for it in trash:
        dt = _parse_iso(it.get("deleted_at"))
        if dt is not None and dt <= cutoff:
            purged += 1
        else:
            kept.append(it)
    if purged:
        save_trash(kept, root)
    return purged


def append_guardian_log(message: str, base_dir: Path | None = None) -> None:
    root = ensure_store(base_dir)
    p = guardian_log_path(root)
    line = f"[{_now_iso()}] {message}\n"
    try:
        with p.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass


def read_guardian_logs(limit: int = 40, base_dir: Path | None = None) -> list[str]:
    p = guardian_log_path(base_dir)
    if not p.is_file():
        return []
    try:
        lines = [ln.strip() for ln in p.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        return lines[-limit:]
    except OSError:
        return []


def audit_and_repair(base_dir: Path | None = None, *, now: datetime | None = None) -> dict[str, Any]:
    root = ensure_store(base_dir)
    cfg = load_config(root)
    cur = now or _now()
    items = load_items(root)
    purged_trash = cleanup_expired_trash(root)
    seen: dict[str, dict[str, Any]] = {}
    deduped = 0
    demoted = 0
    cold_count = 0

    for it in items:
        key = f"{it['source_agent']}::{it['title'].strip().lower()}"
        if key in seen and seen[key]["content"].strip() == it["content"].strip():
            seen[key]["reinforce_count"] = int(seen[key].get("reinforce_count") or 1) + 1
            deduped += 1
        else:
            seen[key] = it

    final_items = list(seen.values())
    for it in final_items:
        heat = compute_memory_heat(it, now=cur, cfg=cfg)
        it["heat_tier"] = heat["heat_tier"]
        if heat["heat_tier"] == "cold":
            cold_count += 1
        if heat["should_demote"]:
            pri = dict(it.get("agent_priorities") or {})
            item_demoted = False
            for aid in list(pri.keys()):
                if pri[aid] == "high":
                    pri[aid] = "low"
                    item_demoted = True
            if item_demoted:
                it["agent_priorities"] = pri
                demoted += 1

    save_items(final_items, root)
    res = {
        "checked_at": cur.isoformat(timespec="seconds"),
        "total_items": len(final_items),
        "deduped": deduped,
        "demoted": demoted,
        "cold_count": cold_count,
        "purged_trash": purged_trash,
    }
    if deduped or purged_trash or demoted:
        append_guardian_log(
            f"[巡检修复] 去重 {deduped} 条，热度自动降权 {demoted} 条（冷记忆 {cold_count} 条），清理过期回收站 {purged_trash} 条",
            root,
        )
    return res


def export_bundle(include_trash: bool = False, base_dir: Path | None = None) -> dict[str, Any]:
    root = ensure_store(base_dir)
    bundle: dict[str, Any] = {
        "schema": "adaptive-memory-bundle/v2",
        "exported_at": _now_iso(),
        "config": load_config(root),
        "items": load_items(root),
    }
    if include_trash:
        bundle["trash"] = load_trash(root)
    return bundle


def import_bundle(bundle: Mapping[str, Any], mode: str = "merge", base_dir: Path | None = None) -> dict[str, Any]:
    root = ensure_store(base_dir)
    raw_items = bundle.get("items")
    if not isinstance(raw_items, list):
        raise ValueError("导入数据缺少有效的 items 列表")
    incoming = [_normalize_item(it) for it in raw_items if isinstance(it, dict)]
    if mode == "replace":
        save_items(incoming, root)
        return {"mode": "replace", "imported": len(incoming), "total": len(incoming)}
    existing = load_items(root)
    by_id = {it["id"]: idx for idx, it in enumerate(existing)}
    added, updated = 0, 0
    for it in incoming:
        if it["id"] in by_id:
            existing[by_id[it["id"]]] = it
            updated += 1
        else:
            existing.insert(0, it)
            added += 1
    save_items(existing, root)
    return {"mode": "merge", "added": added, "updated": updated, "total": len(existing)}


def _agent_instruction_targets(home: Path | None = None) -> list[dict[str, Any]]:
    base = Path(home).expanduser() if home is not None else Path.home()
    return [{"id": a["id"], "label": a["label"], "path": base / a["rel_path"]} for a in KNOWN_AGENTS]


def protocol_block(agent_id: str = "general", base_dir: Path | None = None) -> str:
    root = ensure_store(base_dir)
    cfg = load_config(root)
    syms = symbol_protocol.resolve_all_symbols(cfg.get("symbol_protocol"))
    view_file = agent_md_path(agent_id, root) if agent_id in KNOWN_AGENT_IDS else projects_md_path(root)
    cli_script = Path(__file__).resolve().parent / "memory_cli.py"
    return "\n".join(
        [
            RULE_START,
            f"## 个人神经网记忆与肖像协议（{AGENT_LABELS.get(agent_id, agent_id)} · 零 MCP 纯文件）",
            f"- 专属兜底记忆视图：`{view_file}`（常规检索已由 Hook 极简自动注入，缺失时可查阅）",
            f"- 全系统括号标记协议（凡 adaptive-voice 触发的必要动作统一用 `符号[动作]` 区分普通表情）：`{syms['explicit_write']['symbol']}[写入记忆]` · `{syms['passive_add']['symbol']}[被动新增]` · `{syms['update']['symbol']}[更新记忆]` · `{syms['reinforce']['symbol']}[加强记忆]` · `{syms['sensitive']['symbol']}[敏感记忆]` · `{syms['anomaly']['symbol']}[异常/冲突]` · `{syms['batch']['symbol']}[批量记忆]` · `🧠[召回记忆]` · `🕸️[更新肖像拓扑]` · `🌿[情境关怀]` · `🛠️[代码错题]` · `🧾[防背锅留痕]` · `⏰[自动化任务]` · `🎙️[切换风格]`",
            "- 多 Agent 共享铁律：先信本 Agent 记忆，失败再试其他 Agent 记忆；若发现他人记忆错误，**绝不覆盖对方原文**，通过异步队列追加纠错备注并更新自身已验证记忆。",
            "- 异步不阻塞原则：切勿在写代码/执行任务中途停下来写错题本；任务彻底完成后，通过 `Stop` Hook 自动或极简异步入队落盘（`python3 \"" + str(cli_script) + "\" enqueue ...`）。",
            RULE_END,
        ]
    )


def list_agent_memory_status(home: Path | None = None, base_dir: Path | None = None) -> list[dict[str, Any]]:
    root = ensure_store(base_dir)
    items = load_items(root)
    cfg = load_config(root)
    hook_agents = set(cfg.get("mandatory_hook_agents") or [])
    result: list[dict[str, Any]] = []
    for item in _agent_instruction_targets(home):
        aid = item["id"]
        path: Path = item["path"]
        enabled = False
        if path.is_file():
            try:
                content = path.read_text(encoding="utf-8")
                enabled = (RULE_START in content and RULE_END in content) or (
                    LEGACY_RULE_START in content and LEGACY_RULE_END in content
                )
            except OSError:
                enabled = False
        high_cnt, low_cnt = 0, 0
        for it in items:
            if not it.get("enabled", True):
                continue
            if it.get("global_pinned") or aid in (it.get("target_agents") or []):
                if it.get("global_pinned") or (it.get("agent_priorities") or {}).get(aid) == "high":
                    high_cnt += 1
                else:
                    low_cnt += 1
        result.append(
            {
                "id": aid,
                "label": item["label"],
                "path": str(path),
                "memory_view_path": str(agent_md_path(aid, root)),
                "installed": path.parent.exists(),
                "enabled": enabled,
                "mandatory_hook": aid in hook_agents,
                "high_count": high_cnt,
                "low_count": low_cnt,
                "total_count": high_cnt + low_cnt,
            }
        )
    return result


def _strip_block(content: str, start_marker: str, end_marker: str) -> str:
    if start_marker in content and end_marker in content:
        before = content.split(start_marker, 1)[0]
        after = content.split(end_marker, 1)[1]
        return (before.rstrip() + "\n\n" + after.lstrip()).strip()
    return content


def toggle_agent_memory(
    agent_id: str,
    enabled: bool,
    home: Path | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    targets = {item["id"]: item for item in _agent_instruction_targets(home)}
    if agent_id not in targets:
        raise ValueError(f"未知 Agent：{agent_id}")
    path: Path = targets[agent_id]["path"]
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        block = protocol_block(agent_id=agent_id, base_dir=base_dir)
        content = path.read_text(encoding="utf-8") if path.is_file() else ""
        content = _strip_block(content, LEGACY_RULE_START, LEGACY_RULE_END)
        content = _strip_block(content, RULE_START, RULE_END)
        sep = "\n\n" if content.strip() else ""
        new_content = (content.rstrip() + sep + block + "\n").lstrip("\n")
        _atomic_write_text(path, new_content)
    else:
        if path.is_file():
            content = path.read_text(encoding="utf-8")
            content = _strip_block(content, LEGACY_RULE_START, LEGACY_RULE_END)
            content = _strip_block(content, RULE_START, RULE_END)
            _atomic_write_text(path, (content + "\n") if content else "")
    _sync_markdown_views(load_items(base_dir), base_dir)
    return {"id": agent_id, "enabled": enabled, "path": str(path)}


def sync_agent_protocols(home: Path | None = None, base_dir: Path | None = None) -> list[str]:
    updated: list[str] = []
    for status in list_agent_memory_status(home, base_dir):
        if status["enabled"] or status["id"] in {"claude", "codex"}:
            res = toggle_agent_memory(status["id"], True, home=home, base_dir=base_dir)
            updated.append(res["path"])
    return updated
