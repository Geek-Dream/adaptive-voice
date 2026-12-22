#!/usr/bin/env python3
"""跨平台独立隔离行为采集器（macOS + Windows，100% Python 标准库零依赖）。

核心原则：
1. 与主记忆守护严格进程隔离（独立 PID、独立日志、全链路异常捕获），任何故障绝不影响主记忆系统。
2. 严格按 `portrait_profile.json -> collectors[id].enabled` 开关按需采集，未开启项绝不执行。
3. 支持 6 项跨平台原生采集（不记录按键明文、自动过滤敏感凭据与金融窗口）：
   - `music_listening`：macOS AppleScript / Windows WinRT 媒体中心读取当前播放曲目与播放器；
   - `app_focus_rhythm`：macOS AppleScript / Windows Win32 读取前台活跃软件名与连续专注时长；
   - `keyboard_mouse`：macOS IOHIDSystem / Windows GetLastInputInfo 读取键鼠活跃节律（零弹窗）；
   - `screen_window_ocr`：macOS / Windows 读取前台窗口标题摘要（排除密码/金融窗口）；
   - `browser_habits`：Chrome/Edge/Safari 只读副本提取常访一级域名分类（排除支付/登录）；
   - `clipboard_context`：macOS pbpaste / Windows PowerShell 剪贴板非敏感短线索。
"""
from __future__ import annotations

import argparse
import ctypes
import gc
import hashlib
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
for _p in (str(ROOT), str(SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from scripts import memory_engine, memory_queue_daemon, neural_portrait  # noqa: E402

TELEMETRY_FILENAME = "behavior_telemetry.json"
EXCLUDED_APP_KEYWORDS = ("keychain", "1password", "bitwarden", "keepass", "banking", "alipay", "wechatpay", "支付", "银行")
EXCLUDED_DOMAIN_KEYWORDS = ("bank", "alipay", "pay.", "login", "auth", "oauth", "127.0.0.1", "localhost")


def _now() -> datetime:
    return datetime.now(timezone.utc).astimezone()


def _now_iso() -> str:
    return _now().isoformat(timespec="seconds")


def telemetry_path(base_dir: Path | None = None) -> Path:
    return memory_engine.memory_dir(base_dir) / TELEMETRY_FILENAME


def pid_file_path(base_dir: Path | None = None) -> Path:
    if base_dir is not None:
        return Path(base_dir).expanduser().resolve() / "queue" / "collector.pid"
    return Path.home() / ".local-assistant" / "behavior_collector.pid"


def _default_telemetry() -> dict[str, Any]:
    return {
        "updated_at": "",
        "platform": sys.platform,
        "active_app": "",
        "active_window": "",
        "continuous_active_minutes": 0,
        "idle_seconds": 0,
        "last_rest_at": _now_iso(),
        "app_minutes_today": {},
        "today_date": _now().strftime("%Y-%m-%d"),
        "current_track": None,
        "last_track_sig": "",
        "top_domains": [],
        "last_browser_scan_at": "",
        "recent_clipboard": [],
        "last_clipboard_hash": "",
        "last_errors": {},
    }


def load_telemetry(base_dir: Path | None = None) -> dict[str, Any]:
    tp = telemetry_path(base_dir)
    doc = _default_telemetry()
    if tp.is_file():
        try:
            raw = json.loads(tp.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                doc.update(raw)
        except Exception:
            pass
    today = _now().strftime("%Y-%m-%d")
    if doc.get("today_date") != today:
        doc["today_date"] = today
        doc["app_minutes_today"] = {}
    return doc


def save_telemetry(doc: dict[str, Any], base_dir: Path | None = None) -> None:
    doc["updated_at"] = _now_iso()
    memory_engine._atomic_write_json(telemetry_path(base_dir), doc)


def _run_cmd(cmd: list[str], *, timeout: float = 3.0) -> str:
    kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(cmd, **kwargs)
    return (proc.stdout or "").strip() if proc.returncode == 0 else ""


# ---------------------------------------------------------------------------
# 1. 键鼠活跃节律（仅采集系统级空闲秒数，绝不记录按键内容，macOS + Windows 零弹窗）
# ---------------------------------------------------------------------------

def probe_idle_seconds() -> float | None:
    try:
        if sys.platform == "darwin":
            out = _run_cmd(["ioreg", "-c", "IOHIDSystem"], timeout=2.5)
            m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', out)
            if m:
                return round(int(m.group(1)) / 1_000_000_000.0, 1)
        elif os.name == "nt":
            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

            lii = LASTINPUTINFO()
            lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
            if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
                tick = ctypes.windll.kernel32.GetTickCount()
                return round(max(0, (tick - lii.dwTime)) / 1000.0, 1)
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# 2. 前台活跃软件与窗口标题（macOS AppleScript / Windows Win32）
# ---------------------------------------------------------------------------

def probe_active_app_and_window(*, include_window: bool = False) -> tuple[str, str]:
    try:
        if sys.platform == "darwin":
            app = _run_cmd(
                ["osascript", "-e", 'tell application "System Events" to get name of first application process whose frontmost is true'],
                timeout=2.5,
            )
            win = ""
            if include_window and app:
                low_app = app.lower()
                if not any(k in low_app for k in EXCLUDED_APP_KEYWORDS):
                    win = _run_cmd(
                        [
                            "osascript",
                            "-e",
                            'tell application "System Events" to tell (first application process whose frontmost is true) to get name of front window',
                        ],
                        timeout=2.5,
                    )
            return app[:60], win[:120]
        if os.name == "nt":
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if not hwnd:
                return "", ""
            pid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            app = ""
            if pid.value:
                out = _run_cmd(["tasklist", "/FI", f"PID eq {pid.value}", "/FO", "CSV", "/NH"], timeout=2.5)
                if out and out.startswith('"'):
                    app = out.split('","', 1)[0].strip('"').replace(".exe", "")
            win = ""
            if include_window:
                length = user32.GetWindowTextLengthW(hwnd)
                if 0 < length < 512:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    cand = buf.value.strip()
                    if not any(k in (app + " " + cand).lower() for k in EXCLUDED_APP_KEYWORDS):
                        win = cand[:120]
            return app[:60], win
    except Exception:
        return "", ""
    return "", ""


# ---------------------------------------------------------------------------
# 3. 正在播放的音乐与常用播放器（macOS + Windows WinRT）
# ---------------------------------------------------------------------------

def probe_now_playing() -> dict[str, str] | None:
    try:
        if sys.platform == "darwin":
            script = (
                'if application "Music" is running then\n'
                '  tell application "Music"\n'
                '    if player state is playing then return "Apple Music|||" & (name of current track) & "|||" & (artist of current track)\n'
                '  end tell\n'
                'end if\n'
                'if application "Spotify" is running then\n'
                '  tell application "Spotify"\n'
                '    if player state is playing then return "Spotify|||" & (name of current track) & "|||" & (artist of current track)\n'
                '  end tell\n'
                'end if\n'
                'return ""'
            )
            out = _run_cmd(["osascript", "-e", script], timeout=2.5)
            if "|||" in out:
                player, title, artist = (out.split("|||", 2) + ["", ""])[:3]
                if title.strip():
                    return {"player": player.strip(), "title": title.strip(), "artist": artist.strip()}
            # 兜底：检测网易云 / QQ音乐 进程窗口标题（如 "歌名 - 歌手"）
            for pname, label in (("NeteaseMusic", "网易云音乐"), ("QQMusic", "QQ音乐")):
                w = _run_cmd(
                    [
                        "osascript",
                        "-e",
                        f'tell application "System Events" to if exists process "{pname}" then get name of front window of process "{pname}"',
                    ],
                    timeout=2.0,
                )
                if w and "-" in w and label not in w:
                    parts = [x.strip() for x in w.split("-", 1)]
                    if parts[0]:
                        return {"player": label, "title": parts[0][:40], "artist": (parts[1] if len(parts) > 1 else "")[:30]}
        elif os.name == "nt":
            ps = (
                "Add-Type -AssemblyName System.Runtime.WindowsRuntime;"
                "$mgr = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager,Windows.Media.Control,ContentType=WindowsRuntime]::RequestAsync().GetAwaiter().GetResult();"
                "$s = $mgr.GetCurrentSession();"
                "if ($s -and $s.GetPlaybackInfo().PlaybackStatus -eq 'Playing') {"
                "  $p = $s.TryGetMediaPropertiesAsync().GetAwaiter().GetResult();"
                "  Write-Output ($s.SourceAppUserModelId + '|||' + $p.Title + '|||' + $p.Artist)"
                "}"
            )
            out = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=3.5)
            if "|||" in out:
                player, title, artist = (out.split("|||", 2) + ["", ""])[:3]
                if title.strip():
                    return {"player": player.strip()[:40], "title": title.strip()[:60], "artist": artist.strip()[:40]}
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# 4. 浏览器常访一级域名兴趣（macOS + Windows，仅复制只读副本，绝不锁浏览器）
# ---------------------------------------------------------------------------

def _browser_history_paths() -> list[Path]:
    home = Path.home()
    if sys.platform == "darwin":
        return [
            home / "Library/Application Support/Google/Chrome/Default/History",
            home / "Library/Application Support/Microsoft Edge/Default/History",
            home / "Library/Application Support/BraveSoftware/Brave-Browser/Default/History",
        ]
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData/Local")))
        return [
            local / "Google/Chrome/User Data/Default/History",
            local / "Microsoft/Edge/User Data/Default/History",
            local / "BraveSoftware/Brave-Browser/User Data/Default/History",
        ]
    return [
        home / ".config/google-chrome/Default/History",
        home / ".config/microsoft-edge/Default/History",
    ]


def probe_browser_top_domains(limit: int = 8) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for hp in _browser_history_paths():
        if not hp.is_file():
            continue
        tmp_fd, tmp_path = tempfile.mkstemp(prefix="hist_ro_", suffix=".sqlite")
        os.close(tmp_fd)
        try:
            shutil.copy2(hp, tmp_path)
            conn = sqlite3.connect(f"file:{tmp_path}?mode=ro", uri=True, timeout=2.0)
            try:
                cur = conn.execute("SELECT url, visit_count FROM urls ORDER BY last_visit_time DESC LIMIT 120")
                for url, vcnt in cur.fetchall():
                    host = (urlparse(str(url)).hostname or "").lower()
                    if not host or any(k in host for k in EXCLUDED_DOMAIN_KEYWORDS):
                        continue
                    counts[host] = counts.get(host, 0) + max(1, int(vcnt or 1))
            finally:
                conn.close()
        except Exception:
            continue
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
    ranked = sorted(counts.items(), key=lambda x: -x[1])[:limit]
    return [{"domain": d, "visits": c} for d, c in ranked]


# ---------------------------------------------------------------------------
# 5. 剪贴板非敏感短线索（macOS + Windows，自动拦截密码/密钥）
# ---------------------------------------------------------------------------

def probe_clipboard_snippet() -> str:
    try:
        if sys.platform == "darwin":
            txt = _run_cmd(["pbpaste"], timeout=1.5)
        elif os.name == "nt":
            txt = _run_cmd(["powershell", "-NoProfile", "-NonInteractive", "-Command", "Get-Clipboard -Raw"], timeout=2.0)
        else:
            return ""
        clean = re.sub(r"\s+", " ", txt).strip()
        if not clean or len(clean) < 6 or len(clean) > 400:
            return ""
        if memory_engine.detect_sensitive(clean):
            return ""
        return clean[:180]
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# 单轮采集周期（严格隔离，绝不抛异常）
# ---------------------------------------------------------------------------

def collect_once(base_dir: Path | None = None, *, interval_sec: int = 30) -> dict[str, Any]:
    root = neural_portrait.ensure_portrait_store(base_dir)
    portrait = neural_portrait.load_portrait(root)
    doc = load_telemetry(root)
    if not portrait.get("portrait_enabled", True):
        return {"skipped": True, "reason": "portrait_disabled", "telemetry": doc}

    cols = portrait.get("collectors") or {}
    enabled_ids = [cid for cid, c in cols.items() if isinstance(c, dict) and c.get("enabled")]
    if not enabled_ids:
        return {"skipped": True, "reason": "no_collectors_enabled", "telemetry": doc}

    step_min = round(max(10, interval_sec) / 60.0, 2)
    doc["last_errors"] = {}

    # 1. 键鼠活跃节律
    if "keyboard_mouse" in enabled_ids:
        idle = probe_idle_seconds()
        if idle is not None:
            doc["idle_seconds"] = idle
            if idle >= 300:
                doc["continuous_active_minutes"] = 0
                doc["last_rest_at"] = _now_iso()
            else:
                doc["continuous_active_minutes"] = round(float(doc.get("continuous_active_minutes") or 0) + step_min, 1)

    # 2. 前台应用 & 窗口标题
    if "app_focus_rhythm" in enabled_ids or "screen_window_ocr" in enabled_ids:
        app, win = probe_active_app_and_window(include_window=("screen_window_ocr" in enabled_ids))
        if app:
            doc["active_app"] = app
            if "app_focus_rhythm" in enabled_ids:
                mins = dict(doc.get("app_minutes_today") or {})
                mins[app] = round(float(mins.get(app) or 0) + step_min, 1)
                doc["app_minutes_today"] = mins
        if win and "screen_window_ocr" in enabled_ids:
            doc["active_window"] = win

    # 3. 音乐与常用播放器
    if "music_listening" in enabled_ids:
        np = probe_now_playing()
        doc["current_track"] = np
        if np and np.get("title"):
            sig = f"{np.get('player', '')}::{np.get('title', '')}"
            if sig != doc.get("last_track_sig"):
                doc["last_track_sig"] = sig
                try:
                    memory_queue_daemon.enqueue_write(
                        "music_play",
                        {"title": np["title"], "artist": np.get("artist", ""), "player": np.get("player", "")},
                        source_agent="collector",
                        event_hint="passive_add",
                        base_dir=root,
                    )
                except Exception as exc:
                    doc["last_errors"]["music_listening"] = str(exc)

    # 4. 浏览器兴趣域名（每 10 分钟扫描一次，极低开销）
    if "browser_habits" in enabled_ids:
        last_scan = doc.get("last_browser_scan_at") or ""
        need_scan = True
        if last_scan:
            try:
                dt = datetime.fromisoformat(last_scan)
                if (_now() - dt).total_seconds() < 600:
                    need_scan = False
            except ValueError:
                pass
        if need_scan:
            doms = probe_browser_top_domains(limit=8)
            if doms:
                doc["top_domains"] = doms
            doc["last_browser_scan_at"] = _now_iso()

    # 5. 剪贴板非敏感短线索
    if "clipboard_context" in enabled_ids:
        snip = probe_clipboard_snippet()
        if snip:
            h = hashlib.sha256(snip.encode("utf-8")).hexdigest()[:16]
            if h != doc.get("last_clipboard_hash"):
                doc["last_clipboard_hash"] = h
                clips = list(doc.get("recent_clipboard") or [])
                clips.insert(0, {"at": _now_iso(), "text": snip})
                doc["recent_clipboard"] = clips[:10]

    save_telemetry(doc, root)
    return {"skipped": False, "enabled": enabled_ids, "telemetry": doc}


# ---------------------------------------------------------------------------
# 独立隔离守护进程管理（macOS + Windows 兼容）
# ---------------------------------------------------------------------------

def collector_status(base_dir: Path | None = None) -> dict[str, Any]:
    pf = pid_file_path(base_dir)
    pid = 0
    running = False
    if pf.is_file():
        try:
            pid = int(pf.read_text(encoding="utf-8").strip())
            running = memory_queue_daemon._pid_alive(pid)
        except (OSError, ValueError):
            pid = 0
            running = False
    return {
        "running": running,
        "pid": pid if running else None,
        "platform": sys.platform,
        "telemetry": load_telemetry(base_dir),
    }


def start_collector(base_dir: Path | None = None) -> dict[str, Any]:
    st = collector_status(base_dir)
    if st["running"]:
        return {**st, "message": "跨平台行为采集器已在运行"}
    pf = pid_file_path(base_dir)
    pf.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable or "python3", "-X", "utf8", str(Path(__file__).resolve()), "--loop"]
    if base_dir is not None:
        cmd.extend(["--base-dir", str(Path(base_dir).expanduser().resolve())])
    popen_kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(
            subprocess, "DETACHED_PROCESS", 0
        ) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        popen_kwargs["start_new_session"] = True
    proc = subprocess.Popen(cmd, **popen_kwargs)
    pf.write_text(str(proc.pid), encoding="utf-8")
    time.sleep(0.15)
    return {**collector_status(base_dir), "message": "跨平台行为采集器已启动（独立隔离）"}


def stop_collector(base_dir: Path | None = None) -> dict[str, Any]:
    st = collector_status(base_dir)
    pf = pid_file_path(base_dir)
    if st["running"] and st["pid"]:
        try:
            os.kill(int(st["pid"]), signal.SIGTERM)
        except OSError:
            pass
    try:
        pf.unlink(missing_ok=True)
    except OSError:
        pass
    time.sleep(0.1)
    return {**collector_status(base_dir), "message": "跨平台行为采集器已停止"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cross-Platform Isolated Behavior Collector (macOS & Windows)")
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--base-dir", default="")
    args = parser.parse_args(argv)
    bdir = Path(args.base_dir).expanduser().resolve() if args.base_dir else None

    if args.once or not args.loop:
        res = collect_once(bdir, interval_sec=args.interval)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    pf = pid_file_path(bdir)
    pf.parent.mkdir(parents=True, exist_ok=True)
    pf.write_text(str(os.getpid()), encoding="utf-8")
    running = True

    def _stop(_sig, _frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    iv = max(15, int(args.interval or 30))
    while running:
        try:
            collect_once(bdir, interval_sec=iv)
        except Exception:
            pass
        gc.collect()
        for _ in range(iv):
            if not running:
                break
            time.sleep(1)

    try:
        pf.unlink(missing_ok=True)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
