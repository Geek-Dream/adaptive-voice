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
    "group",      # 关系分组枢纽（如：朋友 / 家人 / 同事）
    "person",     # 具体人物（如：朋友1 / 朋友2 / 兄弟）
    "health",     # 健康关注
    "habit",      # 作息习惯
    "interest",   # 兴趣娱乐（如：玩游戏 / 搞笑图片 / 音乐）
    "music",      # 常听歌曲
    "interaction",# 人物互动/事件（如：发来搞笑图片 / 喊我玩游戏）
    "preference", # 沟通与个人偏好
    "secret",     # L2 高敏个人资料
)

# 人物肖像拓扑严格边界：绝不允许代码/Bug/业务项目条目混入人物画像拓扑
BLOCKED_PORTRAIT_KINDS = {"project", "code", "bugfix", "document", "lesson"}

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
MUSIC_HINT_RE = re.compile(
    r"(?:在听|单曲循环|循环播放|刚听了|喜欢听|放一首|播放|听着)\s*[《「\"']?([^\n《》「」\"'，。,.；;！？?!]{1,28})[》」\"']?"
)

DEFAULT_COLLECTORS: dict[str, dict[str, Any]] = {
    "music_listening": {
        "id": "music_listening",
        "group": "steward",
        "label": "音乐与听歌偏好记录",
        "risk_level": "low",
        "risk_label": "低风险 · 贴心管家",
        "countdown_sec": 3,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "记录常听歌曲、歌手、播放次数与听歌时段（本地存储）。Agent 仅在感知你疲惫、深夜或放松间隙时，作为低优先级建议顺口提议播放，绝不打断正事。",
        "status": "disabled",
    },
    "app_focus_rhythm": {
        "id": "app_focus_rhythm",
        "group": "steward",
        "label": "常用软件与连续专注节律",
        "risk_level": "medium",
        "risk_label": "中低风险 · 节律感知",
        "countdown_sec": 4,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "仅记录前台常用应用名称与连续专注时长（不读取窗口具体内容），帮助 Agent 感知高强度连续工作并自主分析是否需要温和提醒休息、喝水或护眼。",
        "status": "disabled",
    },
    "browser_habits": {
        "id": "browser_habits",
        "group": "steward",
        "label": "浏览器书签与阅读兴趣",
        "risk_level": "medium",
        "risk_label": "中高风险 · 兴趣画像",
        "countdown_sec": 5,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "读取本机浏览器书签与常访站点分类（自动排除无痕模式与支付页）。若肖像授权给第三方中转 Agent，可能暴露个人兴趣与访问习惯，风险由用户自行承担。",
        "whitelist": [],
        "status": "disabled",
    },
    "clipboard_context": {
        "id": "clipboard_context",
        "group": "high_sensitive",
        "label": "剪贴板与临时资料感知",
        "risk_level": "high",
        "risk_label": "高危 · 临时上下文",
        "countdown_sec": 6,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "高风险：感知近期复制的报错、文档片段或链接以辅助上下文衔接。剪贴板可能包含临时验证码、私钥或口令，虽内置敏感特征拦截，但仍需用户自担暴露风险。",
        "status": "disabled",
    },
    "screen_window_ocr": {
        "id": "screen_window_ocr",
        "group": "high_sensitive",
        "label": "屏幕窗口标题与文档上下文",
        "risk_level": "critical",
        "risk_label": "极高危 · 屏幕感知",
        "countdown_sec": 8,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "极高风险：需要系统录屏/窗口访问权限，用于理解当前打开的文档、报错界面或参考资料。涉及全屏隐私暴露风险，故障独立隔离不影响主记忆系统，风险由用户自担。",
        "status": "disabled",
    },
    "keyboard_mouse": {
        "id": "keyboard_mouse",
        "group": "high_sensitive",
        "label": "键鼠活跃节律与操作习惯",
        "risk_level": "critical",
        "risk_label": "极高危 · 输入监控",
        "countdown_sec": 8,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "极高风险：需要系统辅助功能与输入监控权限，仅统计操作活跃度、熬夜规律与常用快捷键；强制排除密码框、钥匙串及金融软件，但依然存在极高隐私风险，需由用户完全自担。",
        "exclude_apps": ["Keychain Access", "1Password", "Bitwarden", "Banking"],
        "status": "disabled",
    },
    "social_apps": {
        "id": "social_apps",
        "group": "high_sensitive",
        "label": "社交/办公通讯软件上下文",
        "risk_level": "extreme",
        "risk_label": "极高危 · 通讯隐私",
        "countdown_sec": 10,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "极高风险：读取微信、钉钉、飞书等白名单工作群或联系人上下文（如运维变更通知），涉及本人及第三方通讯隐私且可能触及软件风控。仅限明确授权与白名单，一切后果由用户承担。",
        "whitelist_apps": [],
        "status": "disabled",
    },
    "credentials_vault": {
        "id": "credentials_vault",
        "group": "high_sensitive",
        "label": "账号密码 / Token / 密钥记忆",
        "risk_level": "extreme",
        "risk_label": "极高危 · 凭据安全",
        "countdown_sec": 10,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "极高风险：允许在本地记忆文件记录测试环境密码、服务器口令或 Token（调用时强制附加 🔒 标记）。若授权给走第三方中转的 Agent，存在凭据外泄风险，请慎重授权。",
        "status": "disabled",
    },
    "financial_identity": {
        "id": "financial_identity",
        "group": "high_sensitive",
        "label": "银行卡 / 账单 / 身份证件极密资料",
        "risk_level": "maximum",
        "risk_label": "最高危 · 绝对极密",
        "countdown_sec": 12,
        "enabled": False,
        "installed": False,
        "isolated_process": True,
        "disclaimer": "最高危险等级：涉及银行卡号、支付密码、个人证件号、资产与敏感财务信息。强烈建议保持关闭！若您执意开启，所有潜在财产与隐私安全风险完全由您本人自行承担。",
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
        "autonomous_care_enabled": True,
        "care_style": "gentle_brief",
        "allow_l2_sensitive_portrait": False,
        "l2_disclaimer_accepted_at": None,
        "disclaimer_records": [],
        "identity": {
            "nickname": "",
            "role": "",
            "language": "",
            "communication_style": "",
            "work_rules": "",
        },
        "health_profile": {
            "conditions": [],
            "diet_taboos": [],
            "sleep_habits": [],
            "care_guidelines": "",
        },
        "music_preferences": [],
        "preferred_players": [],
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


def _default_graph(nickname: str = "") -> dict[str, Any]:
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
                "id": "node_steward_care",
                "label": "Agent 自主情境关怀",
                "kind": "habit",
                "level": "L1",
                "summary": "由 Agent 综合当前时段、工作强度、情绪与健康档案自主分析触发，不走死板定时；可低优先级顺嘴建议常听歌曲",
                "weight": 4.0,
                "attributes": {"trigger": "agent_autonomous"},
                "updated_at": now,
            },
        ],
        "edges": [
            {
                "id": "edge_self_care",
                "source": "node_user_self",
                "target": "node_steward_care",
                "relation": "私人管家关怀",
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
        memory_engine._atomic_write_json(gp, _default_graph(p.get("identity", {}).get("nickname", "")))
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
    if str(kind or "").strip().lower() in BLOCKED_PORTRAIT_KINDS:
        raise ValueError(f"人物肖像拓扑仅记录与人相关的信息，禁止写入代码/业务类节点：{kind}")
    k = kind if kind in VALID_NODE_KINDS else "interaction"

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
    for m in MUSIC_HINT_RE.finditer(text):
        song = m.group(1).strip(" ，。,.;；:：!！?？")
        if 1 <= len(song) <= 28 and not any(bad in song for bad in ("一下", "什么", "音乐", "首歌", "视频")):
            signals.append(
                {
                    "kind": "music",
                    "level": "L1",
                    "label": song,
                    "relation": "常听歌曲",
                    "summary": f"听歌记录：《{song}》",
                    "silent": True,
                }
            )
    # 按 label 去重
    uniq: dict[str, dict[str, Any]] = {}
    for s in signals:
        uniq[f"{s['kind']}:{s['label']}"] = s
    return list(uniq.values())[:6]


def record_music_play(
    title: str,
    *,
    artist: str = "",
    player: str = "",
    mood_tags: list[str] | str | None = None,
    increment: int = 1,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """记录用户播放歌曲、常用播放器及播放次数（低权重后台沉淀，绝不干扰主线任务）。"""
    root = ensure_portrait_store(base_dir)
    portrait = load_portrait(root)
    if not portrait.get("portrait_enabled", True):
        raise PermissionError("人物肖像总开关已关闭，禁止记录听歌偏好")
    clean_title = str(title or "").strip("《》「」\"' ")
    if not clean_title:
        raise ValueError("歌曲名称不能为空")
    clean_artist = str(artist or "").strip()
    clean_player = str(player or "").strip()
    if isinstance(mood_tags, str):
        tags = [t.strip() for t in mood_tags.replace("，", ",").split(",") if t.strip()]
    elif isinstance(mood_tags, list):
        tags = [str(t).strip() for t in mood_tags if str(t).strip()]
    else:
        tags = []

    now = _now_iso()
    tracks = list(portrait.get("music_preferences") or [])
    target = None
    for tr in tracks:
        if isinstance(tr, dict) and tr.get("title", "").strip().lower() == clean_title.lower():
            target = tr
            break

    if target is not None:
        target["play_count"] = max(1, int(target.get("play_count") or 1) + max(1, int(increment or 1)))
        if clean_artist:
            target["artist"] = clean_artist
        if clean_player:
            target["player"] = clean_player
        if tags:
            old_tags = list(target.get("mood_tags") or [])
            for t in tags:
                if t not in old_tags:
                    old_tags.append(t)
            target["mood_tags"] = old_tags[:8]
        target["last_played_at"] = now
    else:
        target = {
            "id": f"trk_{uuid.uuid4().hex[:8]}",
            "title": clean_title,
            "artist": clean_artist,
            "player": clean_player,
            "play_count": max(1, int(increment or 1)),
            "mood_tags": tags,
            "first_played_at": now,
            "last_played_at": now,
        }
        tracks.append(target)

    tracks.sort(key=lambda x: int(x.get("play_count") or 0), reverse=True)
    updates: dict[str, Any] = {"music_preferences": tracks[:60]}
    if clean_player:
        players = list(portrait.get("preferred_players") or [])
        p_obj = next((x for x in players if isinstance(x, dict) and x.get("name", "").lower() == clean_player.lower()), None)
        if p_obj:
            p_obj["count"] = int(p_obj.get("count") or 1) + 1
            p_obj["last_used_at"] = now
        else:
            players.append({"name": clean_player, "count": 1, "last_used_at": now})
        players.sort(key=lambda x: int(x.get("count") or 0), reverse=True)
        updates["preferred_players"] = players[:10]
    save_portrait(updates, root)

    # 同步入神经网图谱
    artist_part = f" - {target['artist']}" if target.get("artist") else ""
    player_part = f" · 播放器:{target['player']}" if target.get("player") else ""
    upsert_graph_node(
        label=f"🎵 {clean_title}",
        kind="music",
        level="L1",
        summary=f"常听歌曲：《{clean_title}》{artist_part}，已播放 {target['play_count']} 次{player_part}"
        + (f"（场景：{'/'.join(target.get('mood_tags') or [])}）" if target.get("mood_tags") else ""),
        relation="常听音乐",
        base_dir=root,
    )
    return target


def upsert_topology_chain(
    nodes_spec: list[Mapping[str, Any]],
    *,
    cross_links: list[Mapping[str, Any]] | None = None,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """写入一条多跳人物关系拓扑链，并支持任意节点间的横向互连。

    示例：
    - 链条：`[王先森(user)] --关系--> [朋友(group)] --包含--> [朋友1(person)] --发来--> [搞笑图片(interaction)]`
    - 横向互连：`[{"source_label": "朋友1", "target_label": "朋友2", "relation": "互相认识"}]`
    """
    root = ensure_portrait_store(base_dir)
    if not load_portrait(root).get("portrait_enabled", True):
        return {"skipped": True, "reason": "portrait_disabled"}

    prev_id = "node_user_self"
    created_nodes: list[dict[str, Any]] = []
    for spec in nodes_spec:
        lbl = str(spec.get("label") or "").strip()
        if not lbl:
            continue
        if lbl in {"node_user_self", "用户本人", load_portrait(root).get("identity", {}).get("nickname", "")}:
            prev_id = "node_user_self"
            continue
        res = upsert_graph_node(
            label=lbl,
            kind=str(spec.get("kind") or "interaction"),
            level=str(spec.get("level") or "L1"),
            summary=str(spec.get("summary") or ""),
            link_to=str(spec.get("link_to") or prev_id),
            relation=str(spec.get("relation") or "相关于"),
            base_dir=root,
        )
        node = res["node"]
        created_nodes.append(node)
        prev_id = node["id"]

    # 横向跨节点连线（如：朋友1 <-> 朋友2 互相认识）
    created_edges: list[dict[str, Any]] = []
    if cross_links:
        g = load_graph(root)
        by_label = {n["label"].strip().lower(): n["id"] for n in g["nodes"]}
        by_id = {n["id"]: n["id"] for n in g["nodes"]}
        for lk in cross_links:
            src = by_id.get(str(lk.get("source_id") or "")) or by_label.get(str(lk.get("source_label") or "").strip().lower())
            dst = by_id.get(str(lk.get("target_id") or "")) or by_label.get(str(lk.get("target_label") or "").strip().lower())
            if src and dst and src != dst:
                edge = link_graph_nodes(
                    src,
                    dst,
                    str(lk.get("relation") or "互相认识"),
                    weight=float(lk.get("weight") or 2.0),
                    base_dir=root,
                )
                created_edges.append(edge)

    return {"skipped": False, "nodes": created_nodes, "cross_edges": created_edges, "graph": load_graph(root)}


def purge_non_portrait_nodes(base_dir: Path | None = None) -> dict[str, Any]:
    """清理误混入人物肖像拓扑图中的代码/业务/项目类节点，恢复纯净的人物关系拓扑。"""
    root = ensure_portrait_store(base_dir)
    g = load_graph(root)
    kept_nodes = []
    removed_ids: set[str] = set()
    for n in g.get("nodes") or []:
        attrs = n.get("attributes") or {}
        if n["id"] == "node_user_self":
            kept_nodes.append(n)
            continue
        # 剔除带 memory_id 的业务项目投影节点，或属于代码/项目/文档类的非人际节点
        if n.get("kind") in BLOCKED_PORTRAIT_KINDS or attrs.get("memory_id"):
            removed_ids.add(n["id"])
        else:
            kept_nodes.append(n)
    kept_edges = [
        e for e in (g.get("edges") or [])
        if e.get("source") not in removed_ids and e.get("target") not in removed_ids
    ]
    g["nodes"] = kept_nodes
    g["edges"] = kept_edges
    save_graph(g, root)
    return {"removed_count": len(removed_ids), "remaining_nodes": len(kept_nodes), "graph": g}


def delete_music_track(track_id: str, base_dir: Path | None = None) -> bool:
    root = ensure_portrait_store(base_dir)
    portrait = load_portrait(root)
    tracks = list(portrait.get("music_preferences") or [])
    kept = [t for t in tracks if not (isinstance(t, dict) and t.get("id") == track_id)]
    if len(kept) < len(tracks):
        save_portrait({"music_preferences": kept}, root)
        return True
    return False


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

    elif kind == "music":
        track = record_music_play(
            label,
            artist=str(signal.get("artist") or ""),
            mood_tags=signal.get("mood_tags"),
            base_dir=root,
        )
        return {"skipped": False, "node": {"id": track["id"], "label": track["title"], "kind": "music"}, "event_type": "reinforce" if track["play_count"] > 1 else "passive_add"}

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
        f"[肖像授权:{aid}|最高{acl.get('max_level', 'L0')}] 称呼:{ident.get('nickname') or '用户'} · 角色:{ident.get('role', '')} · 风格:{ident.get('communication_style', '')}"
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

    # Agent 自主情境关怀上下文（不按系统死板时间段硬触发，由 Agent 综合当下时刻、状态、健康与常听歌单自行分析决策）
    cur = now or _now()
    care_hint = ""
    care_enabled = bool(portrait.get("autonomous_care_enabled", portrait.get("late_night_care_enabled", True)))
    if max_rank >= 1 and acl.get("allow_health_care", False) and care_enabled:
        cond_names = [
            c["name"] for c in (portrait.get("health_profile", {}).get("conditions") or [])
            if isinstance(c, dict) and c.get("name")
        ][:4]
        cond_str = f"健康关注点:{'、'.join(cond_names)}" if cond_names else "暂无已知慢性病史"
        style_map = {
            "gentle_brief": "温和简短（先给技术结论，合适时顺带一句关心，不啰嗦）",
            "warm_proactive": "贴心私人管家（体察情绪、作息与身体状态，主动给予温暖照应）",
            "fatigue_only": "克制静默（仅在察觉明显熬夜、不适或高压疲惫时才开口关心）",
        }
        style_desc = style_map.get(str(portrait.get("care_style") or "gentle_brief"), style_map["gentle_brief"])
        custom_guide = str((portrait.get("health_profile") or {}).get("care_guidelines") or "").strip()
        care_hint = (
            f"当前本地时间 {cur.strftime('%H:%M')}；{cond_str}；关怀风格:{style_desc}。"
            "请由你结合当前对话语气、工作时长与用户状态**自主判断**是否关心以及选用何种方式"
            "（如提醒休息、多喝水、起身走动/上厕所、看会手机放松、或顺口建议听歌等，完全灵活，绝不写死固定动作）。"
        )
        if custom_guide:
            care_hint += f" 补充原则:{custom_guide[:120]}"
        lines.append(f"- 自主情境关怀（Agent 自由分析选择）: {care_hint}")

        # 融入跨平台独立采集器的实时行为节律（只读遥测文件，<1ms，故障完全隔离）
        tp = root / "behavior_telemetry.json"
        if tp.is_file():
            try:
                tel = json.loads(tp.read_text(encoding="utf-8"))
                if isinstance(tel, dict):
                    tel_parts: list[str] = []
                    active_mins = float(tel.get("continuous_active_minutes") or 0)
                    if active_mins >= 5:
                        tel_parts.append(f"连续活跃约 {int(active_mins)} 分钟")
                    app_mins = tel.get("app_minutes_today") or {}
                    if isinstance(app_mins, dict) and app_mins:
                        top_apps = sorted(app_mins.items(), key=lambda x: -float(x[1]))[:3]
                        tel_parts.append("今日常用:" + "/".join(f"{k}({int(v)}m)" for k, v in top_apps if float(v) >= 1))
                    cur_tr = tel.get("current_track")
                    if isinstance(cur_tr, dict) and cur_tr.get("title"):
                        tel_parts.append(f"正在听:《{cur_tr['title']}》({cur_tr.get('player', '')})")
                    top_doms = [d.get("domain") for d in (tel.get("top_domains") or [])[:4] if isinstance(d, dict) and d.get("domain")]
                    if top_doms:
                        tel_parts.append("常访域名:" + ",".join(top_doms))
                    if tel_parts:
                        lines.append(f"- 实时工作节律感知（独立采集器）: {' · '.join(tel_parts)}")
            except Exception:
                pass

        # 后台低权重生活偏好参考（含常用播放器与常听歌单，绝不干扰主任务）
        tracks = [t for t in (portrait.get("music_preferences") or []) if isinstance(t, dict) and t.get("title")]
        players = [p.get("name") for p in (portrait.get("preferred_players") or []) if isinstance(p, dict) and p.get("name")]
        if tracks or players:
            parts_m = []
            if players:
                parts_m.append(f"常用播放器:{'/'.join(players[:3])}")
            if tracks:
                top_songs = "、".join(f"《{t['title']}》({t.get('play_count', 1)}次)" for t in tracks[:3])
                parts_m.append(f"常听:{top_songs}")
            lines.append(
                f"- 生活偏好参考（低优先级，绝不抢主线任务）: {'；'.join(parts_m)}。"
                "仅作为私人管家放松建议的可选素材，切勿为了采偏好而耽误修 bug 或主任务。"
            )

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
