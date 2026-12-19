#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 B 站创作中心拉取账号 / 稿件数据，给本机“数据小报”补上 B 站这一半。

用法：
    python bili_stats.py            # 拉一次，写 state/bili-stats.json
    python bili_stats.py --quiet    # 不打印摘要

数据来自 B 站创作中心自己的接口（用现有 ~/.bili-ai 的登录 cookie），
只看自己的账号：总粉丝 / 总播放 / 本周数据 / 每篇稿件的平均播放进度。
不改任何东西，也不打印 cookie。

注意：B 站后台的“完播”字段叫 rate，单位是万分比（2619 = 平均看到 26.19%），
这个口径是“平均播放进度”，不是严格的“看完整条的人占比”。界面上如实叫它“平均看到”。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "state"
OUT = STATE / "bili-stats.json"
CREDS = Path(os.path.expanduser("~")) / ".bili-ai" / "credentials.json"
MID = 3747586290748226
BASE = "https://member.bilibili.com"
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)


def _session() -> requests.Session:
    creds = json.loads(CREDS.read_text(encoding="utf-8"))
    s = requests.Session()
    for key, name in (
        ("sessdata", "SESSDATA"),
        ("SESSDATA", "SESSDATA"),
        ("bili_jct", "bili_jct"),
        ("buvid3", "buvid3"),
        ("buvid4", "buvid4"),
    ):
        val = creds.get(key)
        if val:
            s.cookies.set(name, str(val), domain=".bilibili.com")
    s.headers.update({"User-Agent": UA, "Referer": "https://member.bilibili.com/"})
    return s


def _get(s: requests.Session, path: str):
    r = s.get(BASE + path, timeout=30)
    r.raise_for_status()
    j = r.json()
    if j.get("code") != 0:
        raise RuntimeError(f"{path} 返回 code={j.get('code')} {j.get('message')}")
    return j.get("data")


def fetch_stats() -> dict:
    s = _session()
    num = _get(s, "/x/web/data/v2/overview/stat/num?period=0&s_locale=zh_CN&tab=1")
    compare = _get(s, "/x/web/data/v2/overview/compare")
    fans = _get(s, "/x/web/data/v2/fans/stat/num?period=0")
    analysis = _get(s, "/x/web/data/playanalysis?copyright=0")
    videos = []
    for v in analysis.get("arc_play_list") or []:
        row = dict(v)
        # rate 是万分比；界面用“平均看到”这个诚实说法。
        row["avg_seen_pct"] = round(float(v.get("rate") or 0) / 100.0, 1)
        videos.append(row)
    videos.sort(key=lambda x: int(x.get("view") or 0), reverse=True)
    return {
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source": "member.bilibili.com 创作中心（仅读取本人账号）",
        "mid": MID,
        "num": num,          # 近一周数据（含 *_last 环比）
        "compare": compare,  # 总量：fans / avs / play / like / new_fans ...
        "fans": fans,        # 粉丝概览：all_fans / follow_last / log_date ...
        "videos": videos,    # 每篇稿件的 view / rate（万分比）/ avg_duration / duration ...
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="拉取 B 站创作中心数据，写 state/bili-stats.json")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    try:
        data = fetch_stats()
    except Exception as e:  # noqa: BLE001
        print(f"[bili-stats] 失败：{e}", file=sys.stderr)
        return 1
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(out)
    if not args.quiet:
        c = data.get("compare") or {}
        print(f"[bili-stats] 已写入 {out}")
        print(f"[bili-stats] 粉丝 {c.get('fans', '?')} · 稿件 {c.get('avs', '?')} · 总播放 {c.get('play', '?')} · 总赞 {c.get('like', '?')}")
        for v in data.get("videos", [])[:3]:
            print(f"[bili-stats] {v.get('title')} | 播放 {v.get('view')} | 平均看到 {v.get('avg_seen_pct')}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
