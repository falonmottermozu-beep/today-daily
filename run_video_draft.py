#!/usr/bin/env python3
"""每日本机任务：同步云端最新一期 → 生成成片 → 上传 B站草稿箱。

由 Windows 计划任务 TodayDailyVideoDraft 每天 08:15 调用（pythonw，无窗口）。
日志：logs/video-draft-task.log
"""

from __future__ import annotations

import datetime as dt
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "logs" / "video-draft-task.log"


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{stamp}] {msg}\n")


def run(cmd: list[str], timeout: int = 1800) -> int:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    log("RUN " + " ".join(cmd))
    try:
        cp = subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        log(f"TIMEOUT after {timeout}s")
        return 1
    out = (cp.stdout or b"").decode("utf-8", "replace")
    err = (cp.stderr or b"").decode("utf-8", "replace")
    with LOG.open("a", encoding="utf-8") as f:
        if out.strip():
            f.write(out if out.endswith("\n") else out + "\n")
        if err.strip():
            f.write(err if err.endswith("\n") else err + "\n")
        f.write(f"EXIT {cp.returncode}\n")
    return cp.returncode


def git_pull() -> bool:
    git = shutil.which("git") or r"C:\Program Files\Git\cmd\git.exe"
    for attempt in range(1, 4):
        rc = run([git, "-C", str(ROOT), "pull", "--ff-only", "origin", "main"], timeout=180)
        if rc == 0:
            return True
        log(f"git pull 第 {attempt} 次失败，等一会儿重试")
        if attempt < 3:
            time.sleep(15)
    return False


def main() -> int:
    date = dt.date.today().isoformat()
    log(f"===== 每日视频草稿任务开始 · {date} =====")
    if not git_pull():
        log("拉取云端最新一期失败，本次跳过")
        return 1
    issue = ROOT / "state" / f"issue-{date}.json"
    if not issue.exists():
        log(f"还没有今天的 issue：{issue}（云端今天可能还没生成）")
        return 1
    py = sys.executable
    if py.lower().endswith("pythonw.exe"):
        cand = Path(py).with_name("python.exe")
        if cand.exists():
            py = str(cand)
    rc = run([py, str(ROOT / "make_video.py"), "--date", date], timeout=1800)
    if rc != 0:
        log("make_video 失败，不上传")
        return 1
    rc = run([py, str(ROOT / "bili_upload_draft.py"), "--date", date], timeout=1200)
    if rc == 0:
        rc_stats = run([py, str(ROOT / "bili_stats.py"), "--quiet"], timeout=180)
        log("B站创作中心数据已刷新" if rc_stats == 0 else "B站创作中心数据刷新失败（不影响今天的草稿）")
    log("完成" if rc == 0 else "上传失败")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
