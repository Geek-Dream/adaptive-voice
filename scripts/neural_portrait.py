#!/usr/bin/env python3
"""神经网级人物肖像引擎（分级权限 + 按 Agent 隔离授权 + 轻图谱扩散激活 + 采集扩展位）。

核心能力：
1. 人物肖像总开关 `portrait_enabled`：关闭后禁止任何肖像记录与注入。
2. 分级隐私档案：
   - L0：沟通偏好、称呼、工作习惯（默认可共享）
   - L1：健康状况、作息习惯、人际关系（如兄弟/家人资料）、情绪状态、深夜关怀规则
   - L2：高敏隐私（登录凭据、账号密码、财务等；默认关闭，开启需递增倒计时与免责声明确认）
3. 按 Agent 细粒度 ACL 授权矩阵（Codex / Claude / Antigravity / OpenCode / Hermes / Kimi）。
4. 轻图谱 `neural_graph.json`：节点 + 带权重的关联边，支持 1~2 跳扩散激活召回与深夜健康关怀联动。
5. 高扩展性可选行为采集插件位（键鼠 / 浏览器习惯 / 常用社交软件）：独立隔离，故障绝不影响主系统。
"""
from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

try:
    from scripts import memory_engine
except ImportError:
    import memory_engine  # type: ignore[no-redef]

PORTRAIT_FILENAME = "portrait_profile.json"
GRAPH_FILENAME = "neural_graph.json"

LEVEL_ORDER = {"L0": 0, "L1": 1, "L2": 2}
VALID_NODE_KINDS = (
    "user",
    "person",
    "health",
    "habit",
    "project",
    "document",
    "event",
    "preference",
    "secret",
)

# 后台静默捕获规则（肖像线索嗅探，不打断用户对话）
RELATION_HINT_RE = re.compile(
    r"(我(?:兄弟|哥们|朋友|同事|老婆|媳妇|女友|对象|父母|爸爸|妈妈|老板|领导|运维|客户)[^\n，。,.；;]{0,36})"
)
HEALTH_HINT_RE = re.compile(
    r"(脂肪肝|肚子疼|胃疼|胃不舒服|头疼|头痛|失眠|熬夜|睡不好|没睡好|发烧|感冒|咳嗽|上火|过敏|拉肚子|"
    r"血压|血糖|尿酸|体检|吃药|颈椎|腰疼|眼睛干|眼累|心脏|心悸|焦虑|压力大|累死|疲惫)"
)
HABIT_HINT_RE = re.compile(
    r"(忌口|不吃[^\s，。]{1,10}|爱吃[^\s，。]{1,10}|喜欢喝[^\s，。]{1,10}|戒糖|控糖|减肥|每天都会|习惯[^\s，。]{1,14})"
)

DEFAULT_COLLECTORS: dict[str, dict[str, Any]] = {
    "browser_habits": {
        "id": "browser_habits",
        "label": "浏览器访问习惯采集器",
        "risk_level": "high",
        "countdown_sec": 5,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "开启后将读取本机浏览器书签与历史访问习惯（仅本地存储）。若允许发送给第三方中转 Agent，可能暴露浏览记录，风险由用户自行承担。",
        "whitelist": [],
        "status": "disabled",
    },
    "keyboard_mouse": {
        "id": "keyboard_mouse",
        "label": "键鼠行为与工作节律采集器",
        "risk_level": "critical",
        "countdown_sec": 8,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "极高风险：需要系统辅助功能/输入监控权限。即便仅作本地活跃时段与习惯统计，仍存在敏感输入暴露风险；严禁对密码框、银行及支付页面生效，一切风险由用户自行承担。",
        "exclude_apps": ["Keychain Access", "1Password", "Bitwarden", "Banking"],
        "status": "disabled",
    },
    "social_apps": {
        "id": "social_apps",
        "label": "常用社交/办公软件上下文采集器",
        "risk_level": "extreme",
        "countdown_sec": 10,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "极高风险：读取社交软件信息涉及极高个人与第三方隐私，且可能触及软件自身风控。仅在明确授权且了解后果的前提下启用，故障自动隔离不影响主记忆系统，风险完全由用户自行承担。",
        "whitelist_apps": [],
        "status": "disabled",
    },
}


def _now() -> datetime:
    return datetime.now(timezone.utc).astimezone()


def _now_iso() -> str:
    return _now().isoformat(timespec="seconds")


def portrait_path(base_dir: Path | None = None) -> Path:
    return memory_engine.memory_dir(base_dir) / PORTRAIT_FILENAME


def graph_path(base_dir: Path | None = None) -> Path:
    return memory_engine.memory_dir(base_dir) / GRAPH_FILENAME


def _default_agent_acl() -> dict[str, dict[str, Any]]:
    acl: dict[str, dict[str, Any]] = {}
    for ag in memory_engine.KNOWN_AGENTS:
        aid = ag["id"]
        is_primary = aid in {"claude", "codex", "antigravity", "opencode"}
        acl[aid] = {
            "enabled": is_primary,
            "max_level": "L1" if is_primary else "L0",
            "allow_health_care": is_primary,
            "silent_background_capture": True,
            "allow_l2_secrets": False,
        }
    return acl


def _default_portrait() -> dict[str, Any]:
    return {
        "version": 2,
        "portrait_enabled": True,
        "silent_health_capture": True,
        "late_night_care_enabled": True,
        "late_night_start_hour": 0,
        "late_night_end_hour": 5,
        "allow_l2_sensitive_portrait": False,
        "l2_disclaimer_accepted_at": None,
        "disclaimer_records": [],
        "identity": {
            "nickname": "王先森",
            "role": "全栈 / AI 应用研发工程师",
            "language": "简体中文（清晰自然、先给结论、少生僻词）",
            "communication_style": "精简硬核、温和幽默、禁止生活化比喻与客套复述",
            "work_rules": "先自检不甩锅；改核心配置前先备份；SQL 原文不精简",
        },
        "health_profile": {
            "conditions": [],
            "diet_taboos": [],
            "sleep_habits": ["经常高强度深夜研发，需留意用眼疲劳与久坐"],
            "care_guidelines": "深夜 00:00~05:00 或流露疲惫/不适时，在给完清晰结论后带一句简短温和的健康关怀。",
        },
        "relationships": [],
        "agent_acl": _default_agent_acl(),
        "collectors": json.loads(json.dumps(DEFAULT_COLLECTORS)),
        "updated_at": _now_iso(),
    }


def _bootstrap_from_legacy_md(base_dir: Path, doc: dict[str, Any]) -> dict[str, Any]:
    """如果本机已有 `~/.local-assistant/core/identity.md` 等旧文件，无损吸收初始摘要。"""
    id_md = base_dir / "identity.md"
    if id_md.is_file():
        try:
            text = id_md.read_text(encoding="utf-8", errors="replace")
            m = re.search(r"称呼用户为[「\"]([^」\"]+)[」\"]", text)
            if m:
                doc["identity"]["nickname"] = m.group(1).strip()
        except OSError:
            pass
    return doc


def _default_graph(nickname: str = "王先森") -> dict[str, Any]:
    now = _now_iso()
    return {
        "version": 2,
        "updated_at": now,
        "nodes": [
            {
                "id": "node_user_self",
                "label": nickname or "用户本人",
                "kind": "user",
                "level": "L0",
                "summary": "核心用户节点（所有个人偏好、健康、人际与项目关系的中心枢纽）",
                "weight": 10.0,
                "attributes": {},
                "updated_at": now,
            },
            {
                "id": "node_late_night_care",
                "label": "深夜健康关怀",
                "kind": "habit",
                "level": "L1",
                "summary": "凌晨 00:00~05:00 仍在工作时，提醒休息与补水并结合健康档案温和关怀",
                "weight": 4.0,
                "attributes": {"trigger": "late_night"},
                "updated_at": now,
            },
        ],
        "edges": [
            {
                "id": "edge_self_care",
                "source": "node_user_self",
                "target": "node_late_night_care",
                "relation": "作息关怀",
                "weight": 4.0,
                "evidence_count": 1,
                "last_seen_at": now,
            }
        ],
    }


def ensure_portrait_store(base_dir: Path | None = None) -> Path:
    root = memory_engine.ensure_store(base_dir)
    pp = portrait_path(root)
    if not pp.is_file():
        doc = _bootstrap_from_legacy_md(root, _default_portrait())
        memory_engine._atomic_write_json(pp, doc)
    gp = graph_path(root)
    if not gp.is_file():
        p = load_portrait(root)
        memory_engine._atomic_write_json(gp, _default_graph(p.get("identity", {}).get("nickname", "王先森")))
    return root


def load_portrait(base_dir: Path | None = None) -> dict[str, Any]:
    root = memory_engine.ensure_store(base_dir)
    pp = portrait_path(root)
    doc = _default_portrait()
    if pp.is_file():
        try:
            raw = json.loads(pp.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                doc.update(raw)
        except Exception:
            pass
    else:
        doc = _bootstrap_from_legacy_md(root, doc)
        memory_engine._atomic_write_json(pp, doc)

    # 补全缺失的 Agent ACL 与采集扩展占位
    acl = _default_agent_acl()
    if isinstance(doc.get("agent_acl"), dict):
        for aid, val in doc["agent_acl"].items():
            if isinstance(val, dict):
                base_acl = acl.get(aid, {
                    "enabled": False, "max_level": "L0", "allow_health_care": False,
                    "silent_background_capture": True, "allow_l2_secrets": False,
                })
                base_acl.update(val)
                acl[aid] = base_acl
    doc["agent_acl"] = acl

    collectors = json.loads(json.dumps(DEFAULT_COLLECTORS))
    if isinstance(doc.get("collectors"), dict):
        for cid, val in doc["collectors"].items():
            if cid in collectors and isinstance(val, dict):
                collectors[cid].update(val)
    doc["collectors"] = collectors
    return doc


def save_portrait(updates: Mapping[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    root = ensure_portrait_store(base_dir)
    doc = load_portrait(root)
    for k, v in updates.items():
        if k == "identity" and isinstance(v, Mapping):
            doc["identity"].update(v)
        elif k == "health_profile" and isinstance(v, Mapping):
            doc["health_profile"].update(v)
        elif k == "agent_acl" and isinstance(v, Mapping):
            for aid, cfg in v.items():
                if isinstance(cfg, Mapping):
                    doc["agent_acl"].setdefault(aid, {}).update(cfg)
        elif k == "collectors" and isinstance(v, Mapping):
            for cid, cfg in v.items():
                if cid in doc["collectors"] and isinstance(cfg, Mapping):
                    doc["collectors"][cid].update(cfg)
                    doc["collectors"][cid]["status"] = "armed" if doc["collectors"][cid].get("enabled") else "disabled"
        else:
            doc[k] = v
    doc["updated_at"] = _now_iso()
    memory_engine._atomic_write_json(portrait_path(root), doc)
    # 同步更新核心节点昵称
    if doc.get("identity", {}).get("nickname"):
        g = load_graph(root)
        for n in g["nodes"]:
            if n["id"] == "node_user_self":
                n["label"] = doc["identity"]["nickname"]
                n["updated_at"] = doc["updated_at"]
                break
        save_graph(g, root)
    return load_portrait(root)


def load_graph(base_dir: Path | None = None) -> dict[str, Any]:
    root = ensure_portrait_store(base_dir)
    gp = graph_path(root)
    try:
        raw = json.loads(gp.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("nodes"), list) and isinstance(raw.get("edges"), list):
            return raw
    except Exception:
        pass
    g = _default_graph()
    memory_engine._atomic_write_json(gp, g)
    return g


def save_graph(graph: Mapping[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    root = ensure_portrait_store(base_dir)
    out = {
        "version": 2,
        "updated_at": _now_iso(),
        "nodes": list(graph.get("nodes") or []),
        "edges": list(graph.get("edges") or []),
    }
    memory_engine._atomic_write_json(graph_path(root), out)
    return out


def upsert_graph_node(
    *,
    label: str,
    kind: str = "event",
    level: str = "L1",
    summary: str = "",
    node_id: str = "",
    attributes: Mapping[str, Any] | None = None,
    link_to: str = "node_user_self",
    relation: str = "相关于",
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """新增或强化一个神经网节点，并自动与中心/指定节点建边强化权重。"""
    root = ensure_portrait_store(base_dir)
    portrait = load_portrait(root)
    if not portrait.get("portrait_enabled", True) and kind in {"person", "health", "habit", "secret"}:
        raise PermissionError("人物肖像总开关已关闭，禁止记录肖像节点")
    lvl = level if level in LEVEL_ORDER else "L1"
    if lvl == "L2" and not portrait.get("allow_l2_sensitive_portrait", False):
        raise PermissionError("未开启 L2 高敏肖像权限，拒绝写入高敏节点")

    g = load_graph(root)
    now = _now_iso()
    clean_label = str(label or "").strip()
    if not clean_label:
        raise ValueError("节点名称不能为空")
    k = kind if kind in VALID_NODE_KINDS else "event"

    target_node = None
    for n in g["nodes"]:
        if (node_id and n["id"] == node_id) or (n["label"].strip().lower() == clean_label.lower() and n["kind"] == k):
            target_node = n
            break

    event_type = "passive_add"
    if target_node is not None:
        if summary and summary.strip() != target_node.get("summary", "").strip():
            target_node["summary"] = summary.strip()
            event_type = "update"
        else:
            event_type = "reinforce"
        target_node["weight"] = round(min(20.0, float(target_node.get("weight") or 1.0) + 0.8), 2)
        target_node["level"] = lvl
        if attributes:
            target_node.setdefault("attributes", {}).update(dict(attributes))
        target_node["updated_at"] = now
    else:
        target_node = {
            "id": node_id or f"node_{uuid.uuid4().hex[:8]}",
            "label": clean_label,
            "kind": k,
            "level": lvl,
            "summary": str(summary or "").strip(),
            "weight": 2.0,
            "attributes": dict(attributes or {}),
            "updated_at": now,
        }
        g["nodes"].append(target_node)

    # 自动建边或强化已有边
    if link_to and link_to != target_node["id"]:
        if any(n["id"] == link_to for n in g["nodes"]):
            rel = str(relation or "相关于").strip()
            edge = None
            for e in g["edges"]:
                if e["source"] == link_to and e["target"] == target_node["id"] and e["relation"] == rel:
                    edge = e
                    break
            if edge is not None:
                edge["weight"] = round(min(20.0, float(edge.get("weight") or 1.0) + 1.0), 2)
                edge["evidence_count"] = int(edge.get("evidence_count") or 1) + 1
                edge["last_seen_at"] = now
            else:
                g["edges"].append(
                    {
                        "id": f"edge_{uuid.uuid4().hex[:8]}",
                        "source": link_to,
                        "target": target_node["id"],
                        "relation": rel,
                        "weight": 2.0,
                        "evidence_count": 1,
                        "last_seen_at": now,
                    }
                )

    save_graph(g, root)
    return {"node": target_node, "event_type": event_type}


def link_graph_nodes(
    source_id: str, target_id: str, relation: str, *, weight: float = 2.0, base_dir: Path | None = None
) -> dict[str, Any]:
    root = ensure_portrait_store(base_dir)
    g = load_graph(root)
    now = _now_iso()
    node_ids = {n["id"] for n in g["nodes"]}
    if source_id not in node_ids or target_id not in node_ids:
        raise KeyError("源节点或目标节点不存在")
    rel = str(relation or "关联").strip()
    for e in g["edges"]:
        if e["source"] == source_id and e["target"] == target_id and e["relation"] == rel:
            e["weight"] = round(min(20.0, float(e.get("weight") or 1.0) + 1.0), 2)
            e["evidence_count"] = int(e.get("evidence_count") or 1) + 1
            e["last_seen_at"] = now
            save_graph(g, root)
            return e
    edge = {
        "id": f"edge_{uuid.uuid4().hex[:8]}",
        "source": source_id,
        "target": target_id,
        "relation": rel,
        "weight": round(float(weight), 2),
        "evidence_count": 1,
        "last_seen_at": now,
    }
    g["edges"].append(edge)
    save_graph(g, root)
    return edge


def delete_graph_node(node_id: str, base_dir: Path | None = None) -> bool:
    if node_id == "node_user_self":
        raise ValueError("不能删除核心用户根节点")
    root = ensure_portrait_store(base_dir)
    g = load_graph(root)
    before = len(g["nodes"])
    g["nodes"] = [n for n in g["nodes"] if n["id"] != node_id]
    g["edges"] = [e for e in g["edges"] if e["source"] != node_id and e["target"] != node_id]
    if len(g["nodes"]) < before:
        save_graph(g, root)
        return True
    return False


def delete_graph_edge(edge_id: str, base_dir: Path | None = None) -> bool:
    root = ensure_portrait_store(base_dir)
    g = load_graph(root)
    before = len(g["edges"])
    g["edges"] = [e for e in g["edges"] if e["id"] != edge_id]
    if len(g["edges"]) < before:
        save_graph(g, root)
        return True
    return False


def extract_portrait_signals(user_text: str) -> list[dict[str, Any]]:
    """从用户输入中无依赖提取人物肖像线索（健康、人际关系、生活习惯），供后台静默入队。"""
    text = str(user_text or "").strip()
    if not text or len(text) < 2:
        return []
    # 避免把设计讨论/假设举例误判为真实健康状态
    if any(k in text for k in ("比如用户", "举例", "假设用户", "比如说如果", "测试一下")):
        return []

    signals: list[dict[str, Any]] = []
    for m in HEALTH_HINT_RE.finditer(text):
        kw = m.group(1)
        signals.append(
            {
                "kind": "health",
                "level": "L1",
                "label": kw,
                "relation": "健康线索",
                "summary": f"对话提及「{kw}」：{text[:120]}",
                "silent": True,
            }
        )
    for m in RELATION_HINT_RE.finditer(text):
        phrase = m.group(1).strip()
        person_m = re.match(r"我(兄弟|哥们|朋友|同事|老婆|媳妇|女友|对象|父母|爸爸|妈妈|老板|领导|运维|客户)", phrase)
        person_label = f"用户的{person_m.group(1)}" if person_m else "相关联系人"
        signals.append(
            {
                "kind": "person",
                "level": "L1",
                "label": person_label,
                "relation": "人际资料",
                "summary": f"关联信息：{phrase}",
                "silent": True,
            }
        )
    for m in HABIT_HINT_RE.finditer(text):
        phrase = m.group(1).strip()
        signals.append(
            {
                "kind": "habit",
                "level": "L1",
                "label": phrase[:18],
                "relation": "生活习惯",
                "summary": f"个人习惯线索：{text[:100]}",
                "silent": True,
            }
        )
    # 按 label 去重
    uniq: dict[str, dict[str, Any]] = {}
    for s in signals:
        uniq[f"{s['kind']}:{s['label']}"] = s
    return list(uniq.values())[:5]


def ingest_portrait_signal(signal: Mapping[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    """将提取到的肖像线索落入图谱与健康/人际档案（受总开关严格拦截）。"""
    root = ensure_portrait_store(base_dir)
    portrait = load_portrait(root)
    if not portrait.get("portrait_enabled", True):
        return {"skipped": True, "reason": "portrait_disabled"}

    kind = str(signal.get("kind") or "event")
    label = str(signal.get("label") or "").strip()
    summary = str(signal.get("summary") or "").strip()
    level = str(signal.get("level") or "L1")
    relation = str(signal.get("relation") or "相关于")

    res = upsert_graph_node(
        label=label,
        kind=kind,
        level=level,
        summary=summary,
        relation=relation,
        base_dir=root,
    )

    # 同步沉淀到结构化肖像档案
    if kind == "health":
        conds = list(portrait["health_profile"].get("conditions") or [])
        if not any(c.get("name") == label for c in conds if isinstance(c, dict)):
            conds.append({"name": label, "note": summary[:120], "first_seen": _now_iso(), "count": 1})
        else:
            for c in conds:
                if isinstance(c, dict) and c.get("name") == label:
                    c["count"] = int(c.get("count") or 1) + 1
                    c["note"] = summary[:120]
                    c["last_seen"] = _now_iso()
        portrait["health_profile"]["conditions"] = conds[-30:]
        save_portrait({"health_profile": portrait["health_profile"]}, root)
    elif kind == "person":
        rels = list(portrait.get("relationships") or [])
        if not any(r.get("label") == label for r in rels if isinstance(r, dict)):
            rels.append({"label": label, "notes": [summary[:120]], "updated_at": _now_iso()})
        else:
            for r in rels:
                if isinstance(r, dict) and r.get("label") == label:
                    notes = list(r.get("notes") or [])
                    if summary[:120] not in notes:
                        notes.append(summary[:120])
                    r["notes"] = notes[-10:]
                    r["updated_at"] = _now_iso()
        save_portrait({"relationships": rels[-30:]}, root)

    return {"skipped": False, "node": res["node"], "event_type": res["event_type"]}


def build_agent_portrait_context(
    agent_id: str,
    *,
    query: str = "",
    now: datetime | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """按 Agent ACL 权限生成极简肖像 + 神经网图谱扩散激活上下文。"""
    root = ensure_portrait_store(base_dir)
    portrait = load_portrait(root)
    if not portrait.get("portrait_enabled", True):
        return {"allowed": False, "reason": "portrait_disabled", "compact_text": "", "care_hint": ""}

    aid = str(agent_id or "codex").strip().lower()
    acl = (portrait.get("agent_acl") or {}).get(aid) or {"enabled": False, "max_level": "L0"}
    if not acl.get("enabled", False):
        return {"allowed": False, "reason": "agent_not_authorized", "compact_text": "", "care_hint": ""}

    max_rank = LEVEL_ORDER.get(str(acl.get("max_level") or "L0"), 0)
    if acl.get("allow_l2_secrets") and portrait.get("allow_l2_sensitive_portrait"):
        max_rank = max(max_rank, 2)

    ident = portrait.get("identity") or {}
    lines = [
        f"[肖像授权:{aid}|最高{acl.get('max_level', 'L0')}] 称呼:{ident.get('nickname', '用户')} · 角色:{ident.get('role', '')} · 风格:{ident.get('communication_style', '')}"
    ]
    if ident.get("work_rules"):
        lines.append(f"- 协作准则: {ident['work_rules']}")

    # 图谱扩散激活（仅输出该 Agent 权限内节点）
    g = load_graph(root)
    allowed_nodes = {
        n["id"]: n
        for n in g["nodes"]
        if LEVEL_ORDER.get(str(n.get("level") or "L1"), 1) <= max_rank
    }

    q_toks = memory_engine._extract_tokens(query)
    activated: dict[str, float] = {}
    for nid, n in allowed_nodes.items():
        if nid == "node_user_self":
            continue
        score = 0.0
        if q_toks:
            ntoks = memory_engine._extract_tokens(f"{n.get('label', '')} {n.get('summary', '')}")
            score += 3.0 * len(q_toks & ntoks)
        if score > 0:
            activated[nid] = score + float(n.get("weight") or 1.0) * 0.2

    # 1 跳邻居扩散（模拟神经网联想）
    neighbor_boost: dict[str, float] = {}
    for e in g["edges"]:
        s, t = e["source"], e["target"]
        w = float(e.get("weight") or 1.0)
        if s in activated and t in allowed_nodes and t != "node_user_self":
            neighbor_boost[t] = neighbor_boost.get(t, 0.0) + activated[s] * 0.45 + w * 0.15
        if t in activated and s in allowed_nodes and s != "node_user_self":
            neighbor_boost[s] = neighbor_boost.get(s, 0.0) + activated[t] * 0.45 + w * 0.15
    for nid, b in neighbor_boost.items():
        activated[nid] = activated.get(nid, 0.0) + b

    # 深夜健康关怀联动
    cur = now or _now()
    care_hint = ""
    if (
        max_rank >= 1
        and acl.get("allow_health_care", False)
        and portrait.get("late_night_care_enabled", True)
    ):
        start_h = int(portrait.get("late_night_start_hour", 0))
        end_h = int(portrait.get("late_night_end_hour", 5))
        in_late_night = (start_h <= cur.hour <= end_h) if start_h <= end_h else (cur.hour >= start_h or cur.hour <= end_h)
        if in_late_night:
            cond_names = [
                c["name"] for c in (portrait.get("health_profile", {}).get("conditions") or [])
                if isinstance(c, dict) and c.get("name")
            ][:3]
            cond_str = f"（结合关注点：{'、'.join(cond_names)}）" if cond_names else ""
            care_hint = f"当前已凌晨 {cur.strftime('%H:%M')}，请在给出清晰结果后自然补一句温和休息/补水关心{cond_str}，不啰嗦。"
            lines.append(f"- 深夜关怀触发: {care_hint}")

    if activated:
        ranked = sorted(activated.items(), key=lambda x: -x[1])[:4]
        for nid, _ in ranked:
            n = allowed_nodes[nid]
            lines.append(f"- 关联节点[{n['kind']}|{n['level']}] {n['label']}: {n.get('summary', '')[:120]}")

    if max_rank >= 1 and acl.get("silent_background_capture", True):
        lines.append("- 静默原则: 对话中涉及个人身体不适/隐私线索由系统后台静默归档，不要在正文中生硬点破监控感。")

    return {
        "allowed": True,
        "max_level": acl.get("max_level", "L0"),
        "compact_text": "\n".join(lines),
        "care_hint": care_hint,
        "activated_node_ids": [nid for nid, _ in sorted(activated.items(), key=lambda x: -x[1])[:4]],
    }
