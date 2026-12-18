#!/usr/bin/env python3
"""双账本存储引擎：代码错题本与优解库 + 防背锅变更审计账本（纯文件、零依赖）。

设计原则：
1. 代码错题本（`code_lessons.jsonl`）：
   - 仅高权召回 `verified=True` 的已验证优解，防止错误记忆污染正确代码；
   - 按 `cwd` + 文件路径 + 报错/场景关键词做极简压缩召回；
   - 支持对比旧写法（`bad_pattern`）与更优写法（`good_pattern`）并累积强化次数。
2. 防背锅变更审计账本（`audit_log.jsonl`）：
   - 独立于 git 自行维护，但顺手记录当时的 `git_branch` 和 `git_commit` 便于交叉核验；
   - 平时 0 Token 静默不注入，仅当用户主动回溯（"之前改过/谁让改的/运维让/上次截图/什么时候改"）时精准检索。
"""
from __future__ import annotations

import json
import re
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

try:
    from scripts import memory_engine
except ImportError:
    import memory_engine  # type: ignore[no-redef]

LESSONS_FILENAME = "code_lessons.jsonl"
AUDIT_FILENAME = "audit_log.jsonl"

AUDIT_TRIGGER_RE = re.compile(
    r"(之前.*改过|以前.*改过|什么时候改|谁让改|谁改的|谁改错|运维让|产品让|之前让你|上次.*截图|"
    r"给你截图|查一下.*记录|变更记录|背锅|哪天改|谁要求|之前处理过|改过.*sql|之前还好好的|刚改完.*报错)",
    re.IGNORECASE,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def lessons_path(base_dir: Path | None = None) -> Path:
    return memory_engine.memory_dir(base_dir) / LESSONS_FILENAME


def audit_path(base_dir: Path | None = None) -> Path:
    return memory_engine.memory_dir(base_dir) / AUDIT_FILENAME


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if not s:
                continue
            try:
                obj = json.loads(s)
                if isinstance(obj, dict):
                    out.append(obj)
            except json.JSONDecodeError:
                continue
    except OSError:
        return []
    return out


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    memory_engine._atomic_write_text(path, text)


def _probe_git_head(project_path: str) -> tuple[str, str]:
    """顺手采集当前目录 git 分支与 commit hash，完全可选、失败直接返回空字符串。"""
    p = str(project_path or "").strip()
    if not p or not Path(p).exists():
        return "", ""
    try:
        branch = subprocess.check_output(
            ["git", "-C", p, "rev-parse", "--abbrev-ref", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.5,
        ).strip()
        commit = subprocess.check_output(
            ["git", "-C", p, "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=1.5,
        ).strip()
        return branch, commit
    except Exception:
        return "", ""


# ---------------------------------------------------------------------------
# 1. 代码错题本与优解库（Code Lessons）
# ---------------------------------------------------------------------------

def list_code_lessons(
    *,
    query: str = "",
    project_path: str = "",
    verified_only: bool = False,
    limit: int = 100,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    rows = _read_jsonl(lessons_path(base_dir))
    q = query.strip().lower()
    pp = project_path.strip().rstrip("/").lower()
    out: list[dict[str, Any]] = []
    for r in rows:
        if verified_only and not bool(r.get("verified", False)):
            continue
        if pp:
            rpp = str(r.get("project_path") or "").rstrip("/").lower()
            if rpp and not (pp.startswith(rpp) or rpp.startswith(pp)):
                continue
        if q:
            hay = " ".join([
                str(r.get("title", "")),
                str(r.get("symptom", "")),
                str(r.get("bad_pattern", "")),
                str(r.get("good_pattern", "")),
                " ".join(r.get("files") or []),
                " ".join(r.get("tags") or []),
            ]).lower()
            if q not in hay:
                continue
        out.append(r)
    out.sort(key=lambda x: (not bool(x.get("verified")), -(int(x.get("reinforce_count") or 1)), x.get("updated_at") or ""), reverse=False)
    out.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
    out.sort(key=lambda x: 0 if x.get("verified") else 1)
    return out[:limit]


def upsert_code_lesson(payload: Mapping[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    """写入或强化一条代码错题/优解记录。"""
    root = memory_engine.ensure_store(base_dir)
    rows = _read_jsonl(lessons_path(root))
    now = _now_iso()

    lid = str(payload.get("id") or "").strip()
    title = str(payload.get("title") or "").strip()
    symptom = str(payload.get("symptom") or "").strip()
    bad_pattern = str(payload.get("bad_pattern") or "").strip()
    good_pattern = str(payload.get("good_pattern") or "").strip()
    if not (title or symptom or good_pattern):
        raise ValueError("错题记录至少需要标题、踩坑特征或已验证优解")
    if not title:
        title = (symptom or good_pattern)[:48]

    files_raw = payload.get("files") or []
    if isinstance(files_raw, str):
        files = [f.strip() for f in files_raw.replace("，", ",").split(",") if f.strip()]
    elif isinstance(files_raw, list):
        files = [str(f).strip() for f in files_raw if str(f).strip()]
    else:
        files = []

    tags_raw = payload.get("tags") or []
    if isinstance(tags_raw, str):
        tags = [t.strip() for t in tags_raw.replace("，", ",").split(",") if t.strip()]
    elif isinstance(tags_raw, list):
        tags = [str(t).strip() for t in tags_raw if str(t).strip()]
    else:
        tags = []

    idx = -1
    for i, r in enumerate(rows):
        if (lid and r.get("id") == lid) or (r.get("title", "").strip().lower() == title.lower()):
            idx = i
            break

    event_type = "passive_add"
    if idx >= 0:
        old = dict(rows[idx])
        same_solution = good_pattern and good_pattern == str(old.get("good_pattern") or "").strip()
        old.update(
            {
                "title": title,
                "project_path": str(payload.get("project_path") or old.get("project_path") or "").strip(),
                "files": files or old.get("files") or [],
                "symptom": symptom or old.get("symptom") or "",
                "bad_pattern": bad_pattern or old.get("bad_pattern") or "",
                "good_pattern": good_pattern or old.get("good_pattern") or "",
                "verified": bool(payload.get("verified", old.get("verified", False))),
                "verification_note": str(payload.get("verification_note") or old.get("verification_note") or "").strip(),
                "tags": tags or old.get("tags") or [],
                "source_agent": str(payload.get("source_agent") or old.get("source_agent") or "manual").strip().lower(),
                "reinforce_count": int(old.get("reinforce_count") or 1) + (1 if same_solution else 0),
                "updated_at": now,
            }
        )
        rows[idx] = old
        event_type = "reinforce" if same_solution else "update"
        saved = old
    else:
        saved = {
            "id": lid or f"les_{uuid.uuid4().hex[:10]}",
            "title": title,
            "project_path": str(payload.get("project_path") or "").strip(),
            "files": files,
            "symptom": symptom,
            "bad_pattern": bad_pattern,
            "good_pattern": good_pattern,
            "verified": bool(payload.get("verified", False)),
            "verification_note": str(payload.get("verification_note") or "").strip(),
            "tags": tags,
            "source_agent": str(payload.get("source_agent") or "manual").strip().lower(),
            "reinforce_count": max(1, int(payload.get("reinforce_count") or 1)),
            "created_at": now,
            "updated_at": now,
        }
        rows.insert(0, saved)

    _write_jsonl(lessons_path(root), rows)
    out = dict(saved)
    out["_event_type"] = event_type
    return out


def delete_code_lesson(lesson_id: str, base_dir: Path | None = None) -> bool:
    root = memory_engine.ensure_store(base_dir)
    rows = _read_jsonl(lessons_path(root))
    kept = [r for r in rows if r.get("id") != lesson_id]
    if len(kept) < len(rows):
        _write_jsonl(lessons_path(root), kept)
        return True
    return False


def recall_code_lessons(
    query: str = "",
    *,
    cwd: str = "",
    top_k: int = 3,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """仅召回已验证（`verified=True`）的代码错题与优解，避免错误经验反噬正确代码。"""
    rows = [r for r in _read_jsonl(lessons_path(base_dir)) if r.get("verified")]
    if not rows:
        return {"items": [], "compact_text": ""}

    q_toks = memory_engine._extract_tokens(query)
    cwd_norm = str(cwd or "").rstrip("/").lower()
    scored: list[tuple[float, dict[str, Any]]] = []

    for r in rows:
        score = 0.0
        rpp = str(r.get("project_path") or "").rstrip("/").lower()
        if cwd_norm and rpp and (cwd_norm.startswith(rpp) or rpp.startswith(cwd_norm)):
            score += 5.0
        if q_toks:
            hay_toks = memory_engine._extract_tokens(
                " ".join([
                    str(r.get("title", "")),
                    str(r.get("symptom", "")),
                    str(r.get("bad_pattern", "")),
                    str(r.get("good_pattern", "")),
                    " ".join(r.get("files") or []),
                    " ".join(r.get("tags") or []),
                ])
            )
            score += 2.5 * len(q_toks & hay_toks)
        if score <= 0:
            continue
        score += min(2.0, 0.3 * max(0, int(r.get("reinforce_count") or 1) - 1))
        scored.append((score, r))

    scored.sort(key=lambda x: -x[0])
    picked = [r for _, r in scored[:top_k]]
    lines = []
    for r in picked:
        bad = f" 避坑:{r['bad_pattern'][:70]}" if r.get("bad_pattern") else ""
        good = f" 优解:{r['good_pattern'][:110]}" if r.get("good_pattern") else ""
        lines.append(f"- [错题已验|{r['id']}|x{r.get('reinforce_count', 1)}] {r['title']}:{bad}{good}")
    return {"items": picked, "compact_text": "\n".join(lines)}


# ---------------------------------------------------------------------------
# 2. 防背锅变更审计账本（Decision & Change Audit Log）
# ---------------------------------------------------------------------------

def append_audit_record(payload: Mapping[str, Any], base_dir: Path | None = None) -> dict[str, Any]:
    """追加一条不可篡改的变更留痕（带精确时间戳、要求方与可选 git commit 锚点）。"""
    root = memory_engine.ensure_store(base_dir)
    rows = _read_jsonl(audit_path(root))
    now_dt = datetime.now(timezone.utc).astimezone()
    now_iso = now_dt.isoformat(timespec="seconds")
    project_path = str(payload.get("project_path") or "").strip()
    git_branch = str(payload.get("git_branch") or "").strip()
    git_commit = str(payload.get("git_commit") or "").strip()
    if project_path and not (git_branch or git_commit):
        git_branch, git_commit = _probe_git_head(project_path)

    files_raw = payload.get("files_changed") or []
    if isinstance(files_raw, str):
        files_changed = [f.strip() for f in files_raw.replace("，", ",").split(",") if f.strip()]
    elif isinstance(files_raw, list):
        files_changed = [str(f).strip() for f in files_raw if str(f).strip()]
    else:
        files_changed = []

    rec = {
        "id": str(payload.get("id") or f"aud_{uuid.uuid4().hex[:10]}"),
        "timestamp": now_iso,
        "date_str": now_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "requester": str(payload.get("requester") or "用户").strip(),
        "reason": str(payload.get("reason") or "").strip(),
        "summary": str(payload.get("summary") or "").strip(),
        "files_changed": files_changed,
        "sql_or_artifact": str(payload.get("sql_or_artifact") or "").strip(),
        "screenshot_ref": str(payload.get("screenshot_ref") or "").strip(),
        "project_path": project_path,
        "git_branch": git_branch,
        "git_commit": git_commit,
        "source_agent": str(payload.get("source_agent") or "manual").strip().lower(),
    }
    if not (rec["summary"] or rec["reason"] or rec["sql_or_artifact"]):
        raise ValueError("审计记录至少需要变更摘要、原因或 SQL/产物内容")

    rows.insert(0, rec)
    _write_jsonl(audit_path(root), rows)
    out = dict(rec)
    out["_event_type"] = "explicit_write"
    return out


def list_audit_records(
    *,
    query: str = "",
    requester: str = "",
    date_prefix: str = "",
    limit: int = 100,
    base_dir: Path | None = None,
) -> list[dict[str, Any]]:
    rows = _read_jsonl(audit_path(base_dir))
    q = query.strip().lower()
    req = requester.strip().lower()
    dp = date_prefix.strip()
    out: list[dict[str, Any]] = []
    for r in rows:
        if req and req not in str(r.get("requester") or "").lower():
            continue
        if dp and not str(r.get("date_str") or "").startswith(dp):
            continue
        if q:
            hay = " ".join([
                str(r.get("date_str", "")),
                str(r.get("requester", "")),
                str(r.get("reason", "")),
                str(r.get("summary", "")),
                str(r.get("sql_or_artifact", "")),
                str(r.get("screenshot_ref", "")),
                " ".join(r.get("files_changed") or []),
            ]).lower()
            if q not in hay:
                continue
        out.append(r)
    return out[:limit]


def delete_audit_record(record_id: str, base_dir: Path | None = None) -> bool:
    root = memory_engine.ensure_store(base_dir)
    rows = _read_jsonl(audit_path(root))
    kept = [r for r in rows if r.get("id") != record_id]
    if len(kept) < len(rows):
        _write_jsonl(audit_path(root), kept)
        return True
    return False


def should_recall_audit(query: str) -> bool:
    return bool(AUDIT_TRIGGER_RE.search(str(query or "")))


def recall_audit_records(
    query: str,
    *,
    cwd: str = "",
    top_k: int = 4,
    force: bool = False,
    base_dir: Path | None = None,
) -> dict[str, Any]:
    """平时 0 Token 静默；仅当用户主动回溯（或 force=True）时召回防背锅变更记录。"""
    if not force and not should_recall_audit(query):
        return {"triggered": False, "items": [], "compact_text": ""}

    rows = _read_jsonl(audit_path(base_dir))
    if not rows:
        return {"triggered": True, "items": [], "compact_text": ""}

    q_toks = memory_engine._extract_tokens(query)
    cwd_norm = str(cwd or "").rstrip("/").lower()
    scored: list[tuple[float, dict[str, Any]]] = []
    for r in rows:
        score = 0.5  # 触发回溯时近期记录保留基础保底分
        rpp = str(r.get("project_path") or "").rstrip("/").lower()
        if cwd_norm and rpp and (cwd_norm.startswith(rpp) or rpp.startswith(cwd_norm)):
            score += 3.0
        if q_toks:
            hay_toks = memory_engine._extract_tokens(
                " ".join([
                    str(r.get("requester", "")),
                    str(r.get("reason", "")),
                    str(r.get("summary", "")),
                    str(r.get("sql_or_artifact", "")),
                    " ".join(r.get("files_changed") or []),
                ])
            )
            score += 2.5 * len(q_toks & hay_toks)
        scored.append((score, r))

    scored.sort(key=lambda x: (-x[0], x[1].get("timestamp") or ""), reverse=False)
    scored.sort(key=lambda x: -x[0])
    picked = [r for _, r in scored[:top_k]]
    lines = []
    for r in picked:
        git_str = f" git:{r['git_branch']}@{r['git_commit']}" if r.get("git_commit") else ""
        sql_str = f" 产物:{r['sql_or_artifact'][:80]}" if r.get("sql_or_artifact") else ""
        lines.append(
            f"- [变更留痕|{r['date_str']}|要求方:{r['requester']}{git_str}] {r['summary'][:120]}{sql_str}"
        )
    return {"triggered": True, "items": picked, "compact_text": "\n".join(lines)}
