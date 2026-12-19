# -*- coding: utf-8 -*-
"""双击“今天干啥”桌面快捷方式时运行：本地服务没起就起一个，然后打开网页。"""
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8765/"


def alive():
    try:
        with urllib.request.urlopen(URL + "api/health", timeout=1.0) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    if not alive():
        (ROOT / "logs").mkdir(exist_ok=True)
        log = (ROOT / "logs" / "server.log").open("ab")
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        subprocess.Popen(
            [sys.executable, str(ROOT / "serve.py")],
            cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT, creationflags=flags,
        )
        for _ in range(65):
            time.sleep(0.2)
            if alive():
                break
    webbrowser.open(URL)


if __name__ == "__main__":
    main()
