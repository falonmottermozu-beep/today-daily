# -*- coding: utf-8 -*-
"""今天干啥 · 本地小服务

1. 把 site/ 当成静态网站提供（默认 http://127.0.0.1:8765/）
2. 提供 POST /api/refresh，网页上的“都不满意？换一批”按钮会调用它，
   它在后台重新跑一遍 radar.py，换一批今天的新点子。

用法：python serve.py [--port 8765]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
LOGS = ROOT / "logs"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_refresh_lock = threading.Lock()
_events_lock = threading.Lock()
_state = {"busy": False, "date": "", "started": 0.0, "finished": 0.0, "ok": None}


class Handler(SimpleHTTPRequestHandler):
    server_version = "TodayDaily/1.0"

    def log_message(self, fmt, *args):
        try:
            LOGS.mkdir(exist_ok=True)
            line = time.strftime("%Y-%m-%d %H:%M:%S ") + (fmt % args) + "\n"
            with (LOGS / "server-access.log").open("a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass

    def end_headers(self):
        # 换一批之后要保证浏览器拿到新的 data.js / data.json，不要用旧缓存。
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, code: int, obj: dict):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/health":
            self._json(200, {"ok": True, "service": "today-daily", "time": time.strftime("%Y-%m-%d %H:%M:%S")})
            return
        if path == "/api/refresh/status":
            self._json(200, {"ok": True, "busy": bool(_state["busy"]), "date": _state["date"],
                             "started": _state["started"], "finished": _state["finished"],
                             "lastOk": _state["ok"]})
            return
        if path == "/api/feedback":
            votes = _load_votes()
            date = (parse_qs(urlparse(self.path).query).get("date") or [""])[0].strip()
            if date:
                votes = [v for v in votes if v.get("date") == date]
            self._json(200, {"ok": True, "votes": votes})
            return
        if path == "/api/analytics":
            date = (parse_qs(urlparse(self.path).query).get("date") or [""])[0].strip()
            if date and not DATE_RE.match(date):
                self._json(400, {"ok": False, "message": "日期格式不对"})
                return
            self._json(200, _events_summary(date))
            return
        return super().do_GET()

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin") or ""
        if origin:
            host = (urlparse(origin).hostname or "").lower()
            if host not in ("127.0.0.1", "localhost", "::1"):
                return False
        return True

    def do_POST(self):
        path = urlparse(self.path).path
        if not self._origin_ok():
            self._json(403, {"ok": False, "message": "只接受本机网页的请求"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(length, 65536)) if length else b""
        data = {}
        if raw:
            try:
                data = json.loads(raw.decode("utf-8"))
            except Exception:
                data = {}
        if not isinstance(data, dict):
            data = {}
        if path == "/api/events":
            self._handle_event(data)
            return
        if path == "/api/feedback":
            self._handle_feedback(data)
            return
        if path != "/api/refresh":
            self._json(404, {"ok": False, "message": "没有这个接口"})
            return
        date = str(data.get("date") or "").strip()
        if not date:
            date = dt.date.today().isoformat()
        if not DATE_RE.match(date):
            self._json(400, {"ok": False, "message": "日期格式不对"})
            return

        if not _refresh_lock.acquire(blocking=False):
            self._json(409, {"ok": False, "busy": True, "message": "正在换，稍等一会儿就好。"})
            return
        _state.update(busy=True, date=date, started=time.time(), finished=0.0, ok=None)
        started = time.time()
        try:
            LOGS.mkdir(exist_ok=True)
            stamp = time.strftime("%Y%m%d-%H%M%S")
            log_path = LOGS / f"refresh-{date}-{stamp}.log"
            try:
                with log_path.open("w", encoding="utf-8") as lf:
                    proc = subprocess.run(
                        [sys.executable, str(ROOT / "radar.py"), "--date", date],
                        cwd=str(ROOT), stdout=lf, stderr=subprocess.STDOUT, timeout=600,
                    )
            except subprocess.TimeoutExpired:
                _state["ok"] = False
                self._json(504, {"ok": False, "message": "这次翻得太久超时了，再点一次试试。"})
                return
            log_text = ""
            try:
                log_text = log_path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                pass
            if proc.returncode == 0:
                _state["ok"] = True
                self._json(200, {"ok": True, "date": date,
                                 "message": "换好了，给你换了一批新点子。",
                                 "seconds": round(time.time() - started, 1)})
            else:
                _state["ok"] = False
                self._json(500, {"ok": False,
                                 "message": "这次没换成，可能热榜没抓全或模型歇了一下，再点一次试试。",
                                 "detail": log_text[-1500:]})
        except Exception as e:  # noqa: BLE001
            _state["ok"] = False
            self._json(500, {"ok": False, "message": "服务器出了点岔子，再点一次试试。", "detail": str(e)[:500]})
        finally:
            _state["busy"] = False
            _state["finished"] = time.time()
            _refresh_lock.release()

    def _handle_feedback(self, data: dict):
        date = str(data.get("date") or "").strip()
        name = str(data.get("name") or "").strip()[:120]
        kind = str(data.get("kind") or "").strip()[:20]
        vote = str(data.get("vote") or "").strip()
        if not DATE_RE.match(date) or not name or vote not in ("up", "down"):
            self._json(400, {"ok": False, "message": "反馈格式不对"})
            return
        votes = [v for v in _load_votes()
                 if not (isinstance(v, dict) and v.get("date") == date and v.get("name") == name)]
        votes.append({"date": date, "name": name, "kind": kind, "vote": vote,
                      "at": time.strftime("%Y-%m-%d %H:%M:%S")})
        store = {"updated": time.strftime("%Y-%m-%d %H:%M:%S"), "votes": votes}
        path = ROOT / "state" / "feedback.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
        self._json(200, {"ok": True, "message": "记下了。下次挑点子会参考你的口味。", "count": len(votes)})

    def _handle_event(self, data: dict):
        etype = str(data.get("type") or "").strip()
        date = str(data.get("date") or "").strip()
        if etype not in ("view", "copy", "idea_click", "refresh", "vote") or (date and not DATE_RE.match(date)):
            self._json(400, {"ok": False, "message": "统计格式不对"})
            return
        ev = {
            "type": etype,
            "date": date,
            "item": str(data.get("item") or "").strip()[:120],
            "kind": str(data.get("kind") or "").strip()[:20],
            "vote": str(data.get("vote") or "").strip()[:8],
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        with _events_lock:
            events = _load_events()
            events.append(ev)
            if len(events) > 5000:
                events = events[-5000:]
            path = ROOT / "state" / "events.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"updated": time.strftime("%Y-%m-%d %H:%M:%S"), "events": events},
                                      ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(path)
        self._json(200, {"ok": True})


def _load_votes() -> list:
    path = ROOT / "state" / "feedback.json"
    try:
        store = json.loads(path.read_text(encoding="utf-8"))
        votes = store.get("votes") if isinstance(store, dict) else store
        return [v for v in votes if isinstance(v, dict)] if isinstance(votes, list) else []
    except Exception:
        return []


def _load_events() -> list:
    path = ROOT / "state" / "events.json"
    try:
        store = json.loads(path.read_text(encoding="utf-8"))
        events = store.get("events") if isinstance(store, dict) else store
        return [e for e in events if isinstance(e, dict)] if isinstance(events, list) else []
    except Exception:
        return []


def _events_summary(date: str = "") -> dict:
    """本机数据小报：浏览 / 复制的动作 / 点子页点击 / 行-不行 投票。"""
    events = _load_events()
    votes = _load_votes()
    if date:
        events = [e for e in events if e.get("date") == date]
        votes = [v for v in votes if v.get("date") == date]
    by_type = Counter(str(e.get("type") or "") for e in events)
    items = Counter()
    for e in events:
        if e.get("type") in ("copy", "idea_click") and e.get("item"):
            items[str(e["item"])] += 1
    kind_votes = Counter(str(v.get("kind") or "未分类") for v in votes)
    return {
        "ok": True,
        "date": date or "全部",
        "views": int(by_type.get("view", 0)),
        "copies": int(by_type.get("copy", 0)),
        "ideaClicks": int(by_type.get("idea_click", 0)),
        "refreshes": int(by_type.get("refresh", 0)),
        "votesUp": sum(1 for v in votes if v.get("vote") == "up"),
        "votesDown": sum(1 for v in votes if v.get("vote") == "down"),
        "byType": dict(by_type),
        "byKindVotes": dict(kind_votes),
        "topItems": [{"name": n, "count": c} for n, c in items.most_common(8)],
        "bili": _load_bili_stats(),
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def _load_bili_stats():
    """读 bili_stats.py 落盘的 B 站数据；还没拉过就返回 None。"""
    path = ROOT / "state" / "bili-stats.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser(description="今天干啥 · 本地预览与换一批")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    args = ap.parse_args()
    try:
        server = ThreadingHTTPServer((args.host, args.port), partial(Handler, directory=str(SITE)))
    except OSError as e:
        print(f"端口 {args.port} 起不来（可能已经开着一个）：{e}", flush=True)
        raise SystemExit(1)
    server.daemon_threads = True
    print(f"今天干啥：http://{args.host}:{args.port}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
