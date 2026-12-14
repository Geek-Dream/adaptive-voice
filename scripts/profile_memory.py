"""Candidate pool for Adaptive Voice profile evolution.

Agents observe signals and write *candidates* here; only an explicit user
acceptance writes to the profile itself. This module is pure standard library
and never imports AgentRelay, so the skill keeps working when installed alone.

Storage layout, next to the profile it feeds::

    profiles/default.md                  the profile (user-approved content only)
    profiles/.candidates.jsonl           pending + rejected candidates
    profiles/.candidates-archive.jsonl   decided candidates, append-only

Each line is one JSON object. The pool is append-only in practice: an existing
candidate with the same field+proposed value gains an occurrence instead of
being duplicated, so repeated signals strengthen one entry.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX
    msvcrt = None

CANDIDATES_NAME = ".candidates.jsonl"
ARCHIVE_NAME = ".candidates-archive.jsonl"
STATE_NAME = "state.json"
TIMELINE_NAME = "timeline.md"

# Signals an agent may report. Identity is deliberately its own category so a
# caller can refuse it wholesale without touching the others.
SOURCE_KINDS = (
    "correction",      # user told the agent to stop/redo something
    "repetition",      # same request three or more times
    "wording",         # how the user phrases their own requests
    "task_type",       # different needs per kind of work
    "preference",      # user stated a like or dislike
    "habit",           # rhythm, working hours, pace
    "health_state",    # body / sleep / fatigue / diet constraints shared by user
    "lifestyle",       # daily routine, hobbies, relaxation preferences
    "identity",        # names, avatars, screenshots - opt-in only
)

STATE_SLOT_LABELS = {
    "health": "近期身体",
    "energy": "睡眠与精力",
    "mood": "情绪与压力",
    "focus": "当前主线",
    "note": "临时提醒",
}
DEFAULT_STATE_TTL_DAYS = 3
MAX_STATE_TTL_DAYS = 90
STATE_VALUE_MAX_CHARS = 240

DEFAULT_MIN_OCCURRENCES = 3
DEFAULT_MIN_CONFIDENCE = 0.6
MAX_EVIDENCE_PER_CANDIDATE = 8
EVIDENCE_MAX_CHARS = 200
SIMILARITY_MERGE_THRESHOLD = 0.72

FIELD_PATTERN = re.compile(r"^[A-Za-z一-鿿][\w一-鿿 -]{0,31}$")
SECRET_PATTERNS = (
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9]{16,}|AIza[0-9A-Za-z_-]{20,})\b"),
    re.compile(r"\b(?:Bearer\s+[A-Za-z0-9._-]{12,}|AKIA[0-9A-Z]{16})\b", re.I),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(
        r"(?:api[_-]?key|access[_-]?token|refresh[_-]?token|secret[_-]?key|password|passwd|cookie|密码|口令|密钥|私钥)"
        r"\s*[:=：是]\s*\S{3,}",
        re.I,
    ),
)
SECRET_FIELD_PATTERN = re.compile(r"(?:密码|口令|密钥|私钥|token|secret|password|cookie|apikey)", re.I)


class CandidateError(ValueError):
    """A candidate cannot be recorded or decided as requested."""


@contextmanager
def _pool_lock(profile_root: Path):
    """Cross-platform advisory file lock for .candidates.jsonl mutations."""
    root = Path(profile_root)
    root.mkdir(parents=True, exist_ok=True)
    lock_path = root / ".candidates.lock"
    with lock_path.open("a+", encoding="utf-8") as handle:
        locked = False
        try:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                locked = True
            elif msvcrt is not None:  # pragma: no cover - Windows
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                locked = True
        except OSError:
            locked = False
        try:
            yield
        finally:
            if locked:
                try:
                    if fcntl is not None:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
                    elif msvcrt is not None:  # pragma: no cover - Windows
                        handle.seek(0)
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass


def _contains_secret(text: str) -> bool:
    sample = str(text or "")
    return any(pattern.search(sample) for pattern in SECRET_PATTERNS)


def _compact_similarity_text(text: str) -> str:
    return re.sub(r"[\s,，。！？!?.、;；:：\"'“”‘’()（）【】\[\]-]+", "", str(text or "").casefold())


def _is_similar_proposal(left: str, right: str) -> bool:
    if left == right:
        return True
    a = _compact_similarity_text(left)
    b = _compact_similarity_text(right)
    if not a or not b:
        return False
    if a == b:
        return True
    shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
    if len(shorter) >= 4 and shorter in longer and len(shorter) / len(longer) >= 0.55:
        return True
    if len(a) < 2 or len(b) < 2:
        return False
    grams_a = {a[i:i + 2] for i in range(len(a) - 1)}
    grams_b = {b[i:i + 2] for i in range(len(b) - 1)}
    dice = (2.0 * len(grams_a & grams_b)) / (len(grams_a) + len(grams_b))
    if dice >= SIMILARITY_MERGE_THRESHOLD:
        return True
    if len(shorter) >= 4:
        return difflib.SequenceMatcher(None, a, b).ratio() >= SIMILARITY_MERGE_THRESHOLD
    return False


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def candidates_path(profile_root: Path) -> Path:
    return Path(profile_root) / CANDIDATES_NAME


def archive_path(profile_root: Path) -> Path:
    return Path(profile_root) / ARCHIVE_NAME


def _atomic_write_lines(path: Path, lines: Iterable[str]) -> None:
    """Write the whole file atomically; readers never see a half-written pool."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent),
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            for line in lines:
                handle.write(line if line.endswith("\n") else line + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _append_line(path: Path, record: Mapping[str, Any]) -> None:
    """Append one record without rewriting the pool (concurrent-safe enough)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())


def _read_records(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    records: list[dict[str, Any]] = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            # A damaged line must not make the whole pool unreadable.
            records.append({"_damaged": True, "_line": number})
            continue
        if isinstance(value, dict):
            records.append(value)
    return records


def _normalize_field(field: str) -> str:
    text = str(field or "").strip()
    if not FIELD_PATTERN.match(text):
        raise CandidateError(
            "字段名只能是中文或字母开头的短名称，例如 称呼、表达风格、structure"
        )
    return text


def _normalize_proposed(proposed: str) -> str:
    text = str(proposed or "").strip()
    if not text:
        raise CandidateError("候选内容不能为空")
    if len(text) > 120:
        raise CandidateError("候选内容过长（上限 120 字），请提炼后再记录")
    return text


def note(
    profile_root: Path,
    *,
    field: str,
    proposed: str,
    evidence: str,
    source: str = "correction",
    confidence: float = 0.6,
    reason: str = "",
) -> dict[str, Any]:
    """Record one observed signal. Never touches the profile itself.

    ``evidence`` must be something the user actually said or sent; an empty
    value is refused so a guess cannot become a candidate.
    """
    field_text = _normalize_field(field)
    if SECRET_FIELD_PATTERN.search(field_text):
        raise CandidateError("禁止记录密码、token、密钥或认证信息相关字段")
    proposed_text = _normalize_proposed(proposed)
    evidence_text = str(evidence or "").strip()
    if not evidence_text:
        raise CandidateError("必须提供用户的真实原话作为证据，不能凭推断记录")
    if _contains_secret(proposed_text) or _contains_secret(evidence_text):
        raise CandidateError("检测到疑似密码、token 或密钥，已拒绝记录候选")
    evidence_text = evidence_text[:EVIDENCE_MAX_CHARS]
    kind = str(source or "").strip()
    if kind not in SOURCE_KINDS:
        raise CandidateError(f"未知信号类型：{kind}；可用：{', '.join(SOURCE_KINDS)}")
    try:
        weight = float(confidence)
    except (TypeError, ValueError) as exc:
        raise CandidateError("confidence 必须是 0 到 1 之间的数字") from exc
    if not 0.0 <= weight <= 1.0:
        raise CandidateError("confidence 必须在 0 到 1 之间")

    root = Path(profile_root)
    pending = candidates_path(root)
    with _pool_lock(root):
        existing = _find_pending(
            _read_records(pending), field_text, proposed_text,
        )
        if existing is not None:
            return _strengthen(pending, existing, evidence_text, weight)

        record = {
            "id": f"cand_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:4]}",
            "created_at": _now(),
            "field": field_text,
            "proposed": proposed_text,
            "source": kind,
            "confidence": round(weight, 2),
            "occurrences": 1,
            "evidence": [evidence_text],
            "reason": str(reason or "").strip()[:200],
            "status": "pending",
        }
        _append_line(pending, record)
        return record


def _find_pending(records: Iterable[Mapping[str, Any]], field: str, proposed: str):
    pending_same_field: list[Mapping[str, Any]] = []
    for record in records:
        if record.get("_damaged"):
            continue
        if record.get("status") != "pending":
            continue
        if record.get("field") != field:
            continue
        if record.get("proposed") == proposed:
            return record
        pending_same_field.append(record)
    for record in pending_same_field:
        if _is_similar_proposal(str(record.get("proposed") or ""), proposed):
            return record
    return None


def _strengthen(
    path: Path, record: Mapping[str, Any], evidence: str, confidence: float,
) -> dict[str, Any]:
    """Add an occurrence to an existing pending candidate."""
    updated = dict(record)
    evidence_list = list(updated.get("evidence") or [])
    if evidence not in evidence_list:
        evidence_list.append(evidence)
    updated["evidence"] = evidence_list[-MAX_EVIDENCE_PER_CANDIDATE:]
    updated["occurrences"] = int(updated.get("occurrences") or 1) + 1
    previous = float(updated.get("confidence") or 0.6)
    updated["confidence"] = round(min(1.0, max(previous, confidence) + 0.05), 2)
    updated["updated_at"] = _now()

    records = _read_records(path)
    for index, item in enumerate(records):
        if item.get("id") == updated.get("id"):
            records[index] = updated
            break
    _atomic_write_lines(
        path, (json.dumps(r, ensure_ascii=False, sort_keys=True) for r in records),
    )
    return updated


def pending(
    profile_root: Path,
    *,
    min_occurrences: int = DEFAULT_MIN_OCCURRENCES,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
) -> list[dict[str, Any]]:
    """Candidates strong enough to show the user, newest signal first."""
    eligible = []
    for record in _read_records(candidates_path(Path(profile_root))):
        if record.get("_damaged") or record.get("status") != "pending":
            continue
        if int(record.get("occurrences") or 0) < min_occurrences:
            continue
        if float(record.get("confidence") or 0) < min_confidence:
            continue
        eligible.append(record)
    eligible.sort(key=lambda r: (r.get("occurrences", 0), r.get("created_at", "")), reverse=True)
    return eligible


def find(profile_root: Path, candidate_id: str) -> dict[str, Any] | None:
    for record in _read_records(candidates_path(Path(profile_root))):
        if record.get("id") == candidate_id:
            return record
    return None


def _decide(
    profile_root: Path, candidate_id: str, status: str, note: str = "",
) -> dict[str, Any]:
    root = Path(profile_root)
    path = candidates_path(root)
    with _pool_lock(root):
        records = _read_records(path)
        target = None
        for record in records:
            if record.get("id") == candidate_id and not record.get("_damaged"):
                target = record
                break
        if target is None:
            raise CandidateError(f"找不到候选：{candidate_id}")
        if target.get("status") != "pending":
            raise CandidateError(f"该候选已处理过（{target.get('status')}）")

        target["status"] = status
        target["decided_at"] = _now()
        if note:
            target["reject_reason"] = str(note)[:200]
        _atomic_write_lines(
            path, (json.dumps(r, ensure_ascii=False, sort_keys=True) for r in records),
        )
        _append_line(archive_path(root), target)
        return target


def accept(profile_root: Path, candidate_id: str) -> dict[str, Any]:
    """Mark accepted; the caller writes the profile field from the record."""
    return _decide(profile_root, candidate_id, "accepted")


def reject(profile_root: Path, candidate_id: str, reason: str = "") -> dict[str, Any]:
    # The reason must be on the record before archiving copies it.
    record = _decide(profile_root, candidate_id, "rejected", note=reason)
    return record


def clear(profile_root: Path, candidate_id: str) -> dict[str, Any]:
    """Drop a candidate without a reason: it is archived, not silently lost."""
    return _decide(profile_root, candidate_id, "cleared")


# ---------------------------------------------------------------------------
# L2 Live State (atomic overwrite + TTL expiration) & L3 Evolution Timeline
# ---------------------------------------------------------------------------
def state_path(profile_root: Path) -> Path:
    return Path(profile_root) / STATE_NAME


def timeline_path(profile_root: Path) -> Path:
    return Path(profile_root) / TIMELINE_NAME


def _parse_iso(value: str) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def _read_state_doc(profile_root: Path) -> dict[str, Any]:
    path = state_path(profile_root)
    if not path.is_file():
        return {"version": 1, "slots": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("slots"), dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"version": 1, "slots": {}}


def _write_state_doc(profile_root: Path, doc: Mapping[str, Any]) -> None:
    path = state_path(profile_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent),
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def append_timeline(profile_root: Path, tag: str, summary: str, *, source: str = "assistant") -> Path:
    """Append a concise timestamped line to profiles/timeline.md (L3 log)."""
    root = Path(profile_root)
    root.mkdir(parents=True, exist_ok=True)
    path = timeline_path(root)
    now_str = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M")
    clean = re.sub(r"\s+", " ", str(summary or "").strip())[:240]
    line = f"- **{now_str}** `[{tag}]` ({source}) {clean}\n"
    if not path.is_file():
        header = "# Adaptive Voice 状态与画像演进时间线\n\n"
        path.write_text(header + line, encoding="utf-8")
    else:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())
    return path


def set_state(
    profile_root: Path,
    slot: str,
    value: str,
    *,
    ttl_days: float = DEFAULT_STATE_TTL_DAYS,
    source: str = "user",
) -> dict[str, Any]:
    """Atomically overwrite one live-state slot with TTL auto-expiration."""
    slot_key = _normalize_field(slot).lower() if re.fullmatch(r"[A-Za-z0-9_-]+", str(slot or "").strip()) else _normalize_field(slot)
    if SECRET_FIELD_PATTERN.search(slot_key):
        raise CandidateError("禁止在实时状态中记录密码、token、密钥或认证信息")
    clean_val = str(value or "").strip()
    if not clean_val:
        raise CandidateError("状态内容不能为空")
    if len(clean_val) > STATE_VALUE_MAX_CHARS:
        raise CandidateError(f"状态内容过长（上限 {STATE_VALUE_MAX_CHARS} 字），请精简后记录")
    if _contains_secret(clean_val):
        raise CandidateError("检测到疑似密码、token 或密钥，已拒绝写入实时状态")
    try:
        ttl = float(ttl_days)
    except (TypeError, ValueError) as exc:
        raise CandidateError("ttl_days 必须是数字") from exc
    if not 0.1 <= ttl <= MAX_STATE_TTL_DAYS:
        raise CandidateError(f"ttl_days 必须在 0.1 到 {MAX_STATE_TTL_DAYS} 之间")

    now_dt = datetime.now(timezone.utc).astimezone()
    expires_ts = now_dt.timestamp() + ttl * 86400.0
    expires_dt = datetime.fromtimestamp(expires_ts, tz=now_dt.tzinfo)
    entry = {
        "slot": slot_key,
        "label": STATE_SLOT_LABELS.get(slot_key, slot_key),
        "value": clean_val,
        "updated_at": now_dt.isoformat(timespec="seconds"),
        "expires_at": expires_dt.isoformat(timespec="seconds"),
        "ttl_days": round(ttl, 2),
        "source": str(source or "user").strip()[:40],
    }

    root = Path(profile_root)
    with _pool_lock(root):
        doc = _read_state_doc(root)
        doc.setdefault("slots", {})[slot_key] = entry
        doc["updated_at"] = entry["updated_at"]
        _write_state_doc(root, doc)
        append_timeline(root, f"state:{slot_key}", f"{entry['label']}：{clean_val}（有效期 {ttl:g} 天）", source=entry["source"])
    return entry


def active_states(
    profile_root: Path,
    *,
    include_expired: bool = False,
    now: datetime | None = None,
) -> list[dict[str, Any]]:
    """Return live-state entries sorted by recency; expired entries are filtered by default."""
    current = now or datetime.now(timezone.utc).astimezone()
    doc = _read_state_doc(Path(profile_root))
    items: list[dict[str, Any]] = []
    for slot_key, raw in (doc.get("slots") or {}).items():
        if not isinstance(raw, dict):
            continue
        exp = _parse_iso(str(raw.get("expires_at") or ""))
        expired = exp is not None and exp <= current
        if expired and not include_expired:
            continue
        item = dict(raw)
        item.setdefault("slot", slot_key)
        item.setdefault("label", STATE_SLOT_LABELS.get(slot_key, slot_key))
        item["expired"] = expired
        items.append(item)
    items.sort(key=lambda r: str(r.get("updated_at") or ""), reverse=True)
    return items


def clear_state(profile_root: Path, slot: str = "") -> dict[str, Any]:
    """Remove a single live-state slot or clear all slots."""
    root = Path(profile_root)
    with _pool_lock(root):
        doc = _read_state_doc(root)
        slots = doc.setdefault("slots", {})
        if slot.strip():
            key = slot.strip().lower() if re.fullmatch(r"[A-Za-z0-9_-]+", slot.strip()) else slot.strip()
            existed = key in slots
            slots.pop(key, None)
            _write_state_doc(root, doc)
            if existed:
                append_timeline(root, f"state:{key}", "已清除该实时状态", source="clear")
            return {"cleared": [key] if existed else [], "remaining": len(slots)}
        keys = list(slots.keys())
        doc["slots"] = {}
        _write_state_doc(root, doc)
        if keys:
            append_timeline(root, "state:all", f"已清空全部实时状态（{len(keys)} 项）", source="clear")
        return {"cleared": keys, "remaining": 0}


def prune_expired_states(profile_root: Path, *, now: datetime | None = None) -> dict[str, Any]:
    """Delete expired live-state entries from state.json."""
    current = now or datetime.now(timezone.utc).astimezone()
    root = Path(profile_root)
    with _pool_lock(root):
        doc = _read_state_doc(root)
        slots = doc.setdefault("slots", {})
        removed: list[str] = []
        for key in list(slots.keys()):
            raw = slots.get(key)
            exp = _parse_iso(str(raw.get("expires_at") or "")) if isinstance(raw, dict) else None
            if exp is not None and exp <= current:
                slots.pop(key, None)
                removed.append(key)
        if removed:
            _write_state_doc(root, doc)
        return {"pruned": removed, "remaining": len(slots)}


def format_live_state_block(profile_root: Path, *, now: datetime | None = None) -> str:
    """Format active live-state entries as a compact Markdown block for prompt injection."""
    items = active_states(profile_root, include_expired=False, now=now)
    if not items:
        return ""
    lines = ["## 当前实时状态（有效期内，过期自动失效）"]
    for item in items:
        day = str(item.get("updated_at") or "")[:16].replace("T", " ")
        lines.append(f"- **{item['label']}**（{day}）：{item['value']}")
    return "\n".join(lines)


def recent_timeline(profile_root: Path, limit: int = 15) -> list[str]:
    path = timeline_path(Path(profile_root))
    if not path.is_file():
        return []
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip().startswith("- ")]
    return list(reversed(lines[-max(1, limit):]))
