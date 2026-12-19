#!/usr/bin/env python3
"""把《今天干啥》某天的成片上传到 B 站草稿箱（只存草稿，不公开发布）。

用法：
    python bili_upload_draft.py [--date YYYY-MM-DD] [--force]

需要本机已有：
  * tools/bilibilicli/package/   （@deluxebear/bilibilicli + Node 版 playwright）
  * DSH bundled node
  * ~/.bili-ai/credentials.json  （bili-cli 的登录 cookie，每次上传前同步到 bilibilicli）
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VIDEO_DIR = ROOT / "video"
STATE_FILE = ROOT / "state" / "bili-uploads.json"
LOG_DIR = ROOT / "logs"
CLI = ROOT / "tools" / "bilibilicli" / "package" / "bin" / "bilibilicli.mjs"
NODE = Path(os.environ.get(
    "DSH_BUNDLED_NODE",
    r"C:\Users\ZhuanZ\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe",
))
DEFAULT_MID = os.environ.get("BILI_MID", "3747586290748226")
DEFAULT_TID = 230  # 科技 → 软件应用（已实测可存草稿）


def _load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_FILE)


def sync_auth() -> Path:
    """把 .bili-ai 的网页 cookie 同步成 bilibilicli 的 auth.json，不打印 cookie 值。"""
    cred_file = Path.home() / ".bili-ai" / "credentials.json"
    cred = json.loads(cred_file.read_text(encoding="utf-8"))
    by_lower = {str(k).lower(): str(v) for k, v in cred.items()}
    names = {"sessdata": "SESSDATA", "bili_jct": "bili_jct", "buvid3": "buvid3"}
    cookies = []
    for key, name in names.items():
        value = by_lower.get(key, "")
        # bili-cli 的凭据里 buvid3 可能为空（之前实测只带 SESSDATA + bili_jct 也能存草稿）；
        # buvid3 有值就带上，没值就跳过，不把它当成登录必需项。
        if not value and key != "buvid3":
            raise RuntimeError(f"{cred_file} 里缺少 {key}")
        if not value:
            continue
        cookies.append({
            "name": name, "value": value, "domain": ".bilibili.com",
            "path": "/", "expires": -1, "httpOnly": False, "secure": True,
            "sameSite": "Lax",
        })
    cookies.append({
        "name": "DedeUserID", "value": DEFAULT_MID, "domain": ".bilibili.com",
        "path": "/", "expires": -1, "httpOnly": False, "secure": True,
        "sameSite": "Lax",
    })
    auth_file = Path.home() / ".bilibilicli" / "profiles" / "default" / "auth.json"
    auth_file.parent.mkdir(parents=True, exist_ok=True)
    auth_file.write_text(
        json.dumps({"savedAt": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "cookies": cookies},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    try:
        os.chmod(auth_file, 0o600)
    except OSError:
        pass
    return auth_file


def _section(md: str, prefix: str) -> str:
    """取出 `## prefix...` 到下一个二级标题之间的内容。"""
    m = re.search(rf"^## {re.escape(prefix)}.*?$\n(.*?)(?=^## |\Z)", md, re.M | re.S)
    return m.group(1).strip() if m else ""


def parse_upload_md(date: str) -> dict:
    md = (VIDEO_DIR / date / "upload.md").read_text(encoding="utf-8")
    titles = [m.group(1).strip() for m in re.finditer(r"^\d+\.\s*(.+?)\s*$", _section(md, "标题"), re.M)]
    desc = _section(md, "简介")
    tag_text = _section(md, "标签")
    tags = re.findall(r"#([^\s#]+)", tag_text)
    if not tags:
        tags = [t.strip() for t in re.split(r"[,，\s]+", tag_text) if t.strip()]
    if not titles or not desc or not tags:
        raise RuntimeError("upload.md 里缺标题/简介/标签")
    return {"titles": titles, "description": desc, "tags": tags}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.date.today().isoformat())
    ap.add_argument("--force", action="store_true", help="即使当天已上传过也不再跳过")
    ap.add_argument("--title", default="", help="覆盖 upload.md 里的标题")
    ap.add_argument("--tid", type=int, default=DEFAULT_TID)
    args = ap.parse_args()
    date = args.date

    state = _load_state()
    old = state.get(date)
    if old and old.get("ok") and not args.force:
        print(f"[{date}] 已上传过 B站草稿（draft_id={old.get('draft_id', '未知')}, cid={old.get('cid', '')}），跳过。")
        return 0

    vdir = VIDEO_DIR / date
    mp4 = vdir / f"{date}.mp4"
    cover = vdir / "cover.png"
    for f in (mp4, cover, vdir / "upload.md"):
        if not f.exists():
            print(f"缺文件：{f}（先运行 python make_video.py --date {date}）", file=sys.stderr)
            return 1
    if not NODE.exists():
        print(f"找不到 node：{NODE}", file=sys.stderr)
        return 1
    if not CLI.exists():
        print(f"找不到 bilibilicli：{CLI}", file=sys.stderr)
        return 1

    sync_auth()
    info = parse_upload_md(date)
    title = args.title.strip() or info["titles"][2 if len(info["titles"]) >= 3 else 0]
    tags = info["tags"]
    if "隐私保护" not in tags and "隐私" in title:
        tags = tags + ["隐私保护", "网络安全"]

    cmd = [
        str(NODE), str(CLI), "video", "draft", "--profile", "default",
        "--file", str(mp4), "--cover-file", str(cover),
        "--title", title, "--tid", str(args.tid),
        "--tags", ",".join(tags), "--description", info["description"],
        "--copyright", "1",
    ]
    print(f"[{date}] 上传到 B站草稿箱：{title}")
    try:
        cp = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, timeout=900)
    except subprocess.TimeoutExpired:
        print("上传超时（900s）", file=sys.stderr)
        return 1
    out = cp.stdout.decode("utf-8", "replace")
    err = cp.stderr.decode("utf-8", "replace")
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOG_DIR / f"bili-draft-{date}-{time.strftime('%H%M%S')}.json"
    log_file.write_text(out, encoding="utf-8")
    if cp.returncode != 0:
        print("bilibilicli 失败：", err[-1000:], file=sys.stderr)
        return 1
    try:
        result = json.loads(out)
    except json.JSONDecodeError:
        print("bilibilicli 返回不是 JSON：", out[:300], file=sys.stderr)
        return 1

    uploaded = result.get("uploaded") or {}
    parsed = uploaded.get("parsed") or {}
    cid = parsed.get("cid") or parsed.get("bizId")
    ok = bool(result.get("ok"))
    if not ok:
        print("上传失败：", out[:500], file=sys.stderr)
        return 1
    state[date] = {
        "ok": True, "title": title, "cid": cid, "tid": args.tid,
        "tags": tags, "uploaded_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "log": log_file.name,
    }
    _save_state(state)
    print(f"[{date}] 成功：已进入 B站草稿箱（未公开发布）。cid={cid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
