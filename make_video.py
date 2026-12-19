#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把今天的《今天干啥》主推，做成一条能直接发 B 站的口播视频。

用法：
    python make_video.py                 # 用 state/issue-*.json 里最新一期
    python make_video.py --date 2026-12-19
    python make_video.py --date 2026-12-19 --tts-only   # 只重做口播和稿子

产物（video/<date>/）：
    <date>.mp4         成片（1920x1080，约 1-2 分钟）
    <date>.srt         字幕文件（画面里也已经烧录了小句字幕）
    cover.png          封面（B 站推荐 1146x717）
    cover-16x9.png     16:9 封面
    script.md          口播稿
    upload.md          标题 / 简介 / 标签 建议
    slides/*.png       每一页的画面
    audio/*.mp3        每一段的口播
"""
from __future__ import annotations

import argparse
import asyncio
import html
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE = ROOT / "state"
OUTBASE = ROOT / "video"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
VOICE = "zh-CN-YunxiNeural"
RATE = "+8%"
SITE_URL = "https://falonmottermozu-beep.github.io/today-daily/"
BILI_URL = "https://space.bilibili.com/3747586290748226"


# ------------------------------------------------------------------ 工具
def find_ffmpeg(name: str) -> str:
    here = Path(sys.executable).resolve().parent / "Scripts"
    for cand in (here / (name + ".exe"), here / name):
        if cand.exists():
            return str(cand)
    w = shutil.which(name)
    if w:
        return w
    raise SystemExit("找不到 " + name)


FFMPEG = find_ffmpeg("ffmpeg")
FFPROBE = find_ffmpeg("ffprobe")


def E(s) -> str:
    return html.escape(str(s or "").strip())


def dur_of(path: Path) -> float:
    out = subprocess.check_output(
        [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        text=True, encoding="utf-8",
    )
    return float(json.loads(out)["format"]["duration"])


def pick_fs(text: str, big=70, mid=58, small=50) -> int:
    n = len(text)
    if n <= 38:
        return big
    if n <= 82:
        return mid
    if n <= 128:
        return small
    return 44


def load_issue(date: str | None) -> tuple[str, dict]:
    if date:
        p = STATE / f"issue-{date}.json"
    else:
        cands = sorted(STATE.glob("issue-????-??-??.json"))
        if not cands:
            raise SystemExit("state 里还没有 issue-*.json，先跑 python radar.py")
        p = cands[-1]
        date = p.stem.replace("issue-", "")
    if not p.exists():
        raise SystemExit("没有 " + str(p))
    return date, json.loads(p.read_text(encoding="utf-8"))


# ------------------------------------------------------------------ 稿子
def build_segments(issue: dict) -> list[dict]:
    m = issue["main"]
    name = m.get("name", "")
    kind = m.get("kind", "")
    today_line = issue.get("today_line", "")
    what = m.get("what", "")
    why_now = m.get("why_now", "")
    who = m.get("who", "")
    pain = m.get("pain", "")
    product = m.get("product", "")
    sell = m.get("sell", "")
    money = m.get("money", "")
    cost = m.get("cost", "")
    when = m.get("time", "")
    first = m.get("first_step", "")
    risk = m.get("risk", "")

    return [
        {
            "n": 1, "style": "cover", "kicker": "TODAY'S PICK",
            "head": name,
            "say": f"{today_line}今天给你推荐一个今天就能动手的点子：{name}。",
            "fs": 1,
        },
        {
            "n": 2, "style": "body", "kicker": "WHAT IT IS", "head": "它是干嘛的？",
            "say": f"它是干嘛的？{what}",
            "html": f'<p class="plain" style="font-size:{pick_fs(what, 78, 68, 58)}px">{E(what)}</p>',
        },
        {
            "n": 3, "style": "body", "kicker": "WHY NOW", "head": "为什么是现在？",
            "say": f"为什么是现在？{why_now}",
            "html": f'<p class="plain" style="font-size:{pick_fs(why_now, 68, 58, 50)}px">{E(why_now)}</p>',
        },
        {
            "n": 4, "style": "body", "kicker": "WHO & PAIN", "head": "谁最需要它？",
            "say": f"谁最需要它？{who}。{pain}",
            "html": (
                '<div class="block"><div class="label">给谁用</div>'
                f'<div class="b1">{E(who)}</div></div>'
                '<div class="block"><div class="label">他们卡在哪</div>'
                f'<div class="b2">{E(pain)}</div></div>'
            ),
        },
        {
            "n": 5, "style": "body", "kicker": "WHAT IT LOOKS LIKE", "head": "做出来长什么样？",
            "say": f"做出来长什么样？{product}一句话记住它：{sell}。",
            "html": (
                f'<p class="plain" style="font-size:{pick_fs(product, 58, 52, 46)}px">{E(product)}</p>'
                f'<div class="callout">{E(sell)}</div>'
            ),
        },
        {
            "n": 6, "style": "body", "kicker": "HOW IT MAKES MONEY", "head": "钱从哪来？",
            "say": f"钱从哪来？{money}",
            "html": f'<p class="plain" style="font-size:{pick_fs(money, 68, 58, 52)}px">{E(money)}</p>',
        },
        {
            "n": 7, "style": "body", "kicker": "COST & TIME", "head": "难不难做？",
            "say": f"做起来难吗？{cost}{when}就能做出来。第一步：{first}",
            "html": (
                '<div class="stats">'
                f'<div class="stat"><span class="lab">要花多少钱</span><div class="val" style="font-size:40px">{E(cost)}</div></div>'
                f'<div class="stat" style="background:#F5C84B"><span class="lab">要做多久</span><div class="val big">{E(when)}</div></div>'
                '</div>'
                f'<div class="block"><div class="label">第一步先干啥</div><div class="b2" style="font-size:46px;color:#1B1812;font-weight:700">{E(first)}</div></div>'
            ),
        },
        {
            "n": 8, "style": "dark", "kicker": "ONE MORE THING", "head": "做之前，记住这一条",
            "say": f"要注意的是：{risk}如果你今天想找点事干，这个方向可以关注一下。我是今天干啥，每天给你推荐一个能落地的点子，明天见。",
            "html": f'<p class="dark-risk">{E(risk)}</p><div class="cta">关注「今天干啥」<span>—— 每天一个能落地的点子，明天见。</span></div>',
        },
    ]


# ------------------------------------------------------------------ HTML 设计
CSS = r"""
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:100%;height:100%;overflow:hidden}
body{background:#F3EDDE;color:#1B1812;font-family:"Microsoft YaHei","Microsoft YaHei UI","PingFang SC",sans-serif;position:relative}
body::before{content:"";position:absolute;right:-220px;top:-200px;width:820px;height:820px;border-radius:50%;
 background:radial-gradient(circle at center, rgba(245,200,75,.62), rgba(245,200,75,0) 68%);z-index:0}
body::after{content:"";position:absolute;left:-180px;bottom:-280px;width:620px;height:620px;border-radius:50%;
 background:radial-gradient(circle at center, rgba(210,71,31,.13), rgba(210,71,31,0) 70%);z-index:0}
.frame{position:relative;z-index:1;width:100%;height:100%;padding:58px 100px 46px;display:flex;flex-direction:column}
.top{display:flex;align-items:center;justify-content:space-between;border-bottom:3px solid #1B1812;padding-bottom:22px;flex:none}
.brand{display:flex;align-items:center;gap:16px}
.mark{width:60px;height:60px;border-radius:15px;background:#1B1812;color:#F5C84B;display:flex;align-items:center;justify-content:center;font-size:46px;font-weight:900;line-height:1}
.bname{font-size:42px;font-weight:900;letter-spacing:1px}
.bsub{font-size:27px;color:#6B6151;margin-left:8px;font-weight:500}
.counter{font-family:Consolas,"Courier New",monospace;font-size:28px;color:#6B6151;letter-spacing:2px}
.kicker{margin-top:52px;color:#D2471F;font-size:28px;font-weight:800;letter-spacing:5px}
h1{font-size:96px;line-height:1.15;letter-spacing:-3px;font-weight:900;margin-top:10px;margin-bottom:36px;flex:none}
.content{flex:1;min-height:0;display:flex;flex-direction:column;justify-content:center}
.plain{font-weight:800;line-height:1.56;letter-spacing:-.5px}
.block{margin-bottom:6px}
.label{font-size:28px;font-weight:800;color:#D2471F;letter-spacing:3px;margin-bottom:12px}
.b1{font-size:56px;font-weight:800;line-height:1.45;margin-bottom:34px}
.b2{font-size:48px;font-weight:500;line-height:1.6;color:#3F382C}
.callout{display:inline-block;align-self:flex-start;background:#F5C84B;font-size:62px;font-weight:900;padding:12px 32px 16px;border:3px solid #1B1812;box-shadow:8px 8px 0 #1B1812;margin-top:36px;line-height:1.28}
.stats{display:flex;gap:24px;margin-bottom:32px}
.stat{flex:1;border:3px solid #1B1812;background:#FBF7EE;padding:22px 28px 26px;box-shadow:6px 6px 0 #1B1812;display:flex;flex-direction:column;justify-content:center;min-height:180px}
.stat .lab{font-size:26px;color:#5B5141;font-weight:700;letter-spacing:1px;margin-bottom:8px}
.stat .val{font-size:42px;font-weight:800;line-height:1.35}
.stat .val.big{font-size:86px;font-weight:900;letter-spacing:-2px;line-height:1.1}
.foot{margin-top:auto;padding-top:20px;border-top:3px solid #1B1812;display:flex;justify-content:space-between;font-size:27px;color:#6B6151;flex:none}
.foot b{color:#1B1812}
/* ---------- cover ---------- */
body.cover .kicker{margin-top:52px}
.cover-title{font-size:168px;line-height:1.12;letter-spacing:-6px;font-weight:900;margin-top:14px;flex:none}
.cover-title .hl{background:linear-gradient(transparent 68%, #F5C84B 68%);padding:0 8px 0 2px;box-decoration-break:clone;-webkit-box-decoration-break:clone}
.cover-what{font-size:48px;font-weight:800;line-height:1.5;margin-top:34px;max-width:1640px;flex:none}
.cover-chips{display:flex;gap:18px;margin-top:36px;flex:none;flex-wrap:wrap}
.chip{border:3px solid #1B1812;border-radius:999px;padding:12px 30px;font-size:32px;font-weight:800;background:#FBF7EE;line-height:1.3}
.chip.y{background:#F5C84B}
.cover-gap{flex:1}
/* ---------- dark ---------- */
body.dark{background:#1B1812;color:#F3EDDE}
body.dark::before{background:radial-gradient(circle at center, rgba(210,71,31,.55), rgba(210,71,31,0) 68%)}
body.dark::after{background:radial-gradient(circle at center, rgba(245,200,75,.20), rgba(245,200,75,0) 70%)}
body.dark .top,body.dark .foot{border-color:#F3EDDE}
body.dark .bsub,body.dark .counter,body.dark .foot{color:#BEB29A}
body.dark .foot b{color:#F3EDDE}
body.dark .kicker{color:#F5C84B}
body.dark .label{color:#F5C84B}
.dark-risk{font-size:60px;font-weight:800;line-height:1.55;max-width:1640px}
.cta{margin-top:54px;font-size:48px;font-weight:900;color:#F5C84B;letter-spacing:0}
.cta span{display:inline;font-size:38px;font-weight:700;color:#F3EDDE;letter-spacing:0}
"""


def topbar(n: int, total: int = 8) -> str:
    return (
        '<div class="top">'
        '<div class="brand"><div class="mark">✳</div>'
        '<span class="bname">今天干啥</span><span class="bsub">每天一个能落地的点子</span></div>'
        f'<div class="counter">{n:02d} / {total:02d}</div>'
        '</div>'
    )


def foot(issue: dict) -> str:
    m = issue["main"]
    return (
        '<div class="foot">'
        f'<span>今天推荐 · <b>{E(m.get("name"))}</b></span>'
        f'<span>{E(issue.get("date"))} · 每天一个能落地的点子</span>'
        '</div>'
    )


def slide_html(issue: dict, seg: dict) -> str:
    m = issue["main"]
    style = seg["style"]
    n = seg["n"]
    if style == "cover":
        name = m.get("name", "")
        name_len = len(name)
        fs = 168 if name_len <= 7 else 140 if name_len <= 9 else 116 if name_len <= 11 else 98
        cost_short = str(m.get("cost", "")).strip()
        if len(cost_short) > 14:
            cost_short = "几乎不花钱" if "不花钱" in cost_short else cost_short[:14] + "…"
        chips = (
            f'<span class="chip">{E(m.get("kind"))}</span>'
            f'<span class="chip y">{E(m.get("time"))}</span>'
            f'<span class="chip">卖点：{E(m.get("sell"))}</span>'
        )
        body = (
            topbar(n)
            + f'<div class="kicker">{E(seg["kicker"])}</div>'
            + f'<h1 class="cover-title" style="font-size:{fs}px"><span class="hl">{E(name)}</span></h1>'
            + f'<p class="cover-what">{E(m.get("what"))}</p>'
            + f'<div class="cover-chips">{chips}</div>'
            + '<div class="cover-gap"></div>'
            + foot(issue)
        )
        return (
            '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>'
            + CSS + '</style></head><body class="cover"><div class="frame">' + body + '</div></body></html>'
        )
    cls = "dark" if style == "dark" else ""
    body = (
        topbar(n)
        + f'<div class="kicker">{E(seg["kicker"])}</div>'
        + f'<h1>{E(seg["head"])}</h1>'
        + f'<div class="content">{seg["html"]}</div>'
        + foot(issue)
    )
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><style>'
        + CSS + f'</style></head><body class="{cls}"><div class="frame">' + body + '</div></body></html>'
    )


def render_screens(htmls: list[str], slides_dir: Path, cover: Path) -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=CHROME, headless=True)
        ctx = b.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        page = ctx.new_page()
        for i, h in enumerate(htmls, 1):
            page.set_content(h, wait_until="load")
            page.wait_for_timeout(120)
            page.screenshot(path=str(slides_dir / f"slide-{i:02d}.png"))
        ctx.close()

        cctx = b.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        cp = cctx.new_page()
        cp.set_content(htmls[0], wait_until="load")
        cp.wait_for_timeout(120)
        c16 = cover.parent / "cover-16x9.png"
        cp.screenshot(path=str(c16))

        # B 站推荐 1146x717（16:10）：用 16:9 封面铺满宽度，上下补同色纸底。
        from PIL import Image
        im = Image.open(c16).convert("RGB")
        w = 1146
        im2 = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        out = Image.new("RGB", (1146, 717), (243, 237, 222))
        top = (717 - im2.height) // 2
        out.paste(im2, (0, top))
        out.save(cover)
        b.close()


# ------------------------------------------------------------------ 口播 / 视频
async def tts_all(segs: list[dict], audio_dir: Path) -> None:
    import edge_tts
    for seg in segs:
        out = audio_dir / f"seg-{seg['n']:02d}.mp3"
        key = audio_dir / f"seg-{seg['n']:02d}.txt"
        say = str(seg["say"]).strip()
        cached = key.exists() and key.read_text(encoding="utf-8").strip() == say
        if out.exists() and out.stat().st_size > 500 and cached:
            seg["dur"] = dur_of(out)
            continue
        last = None
        for attempt in range(3):
            try:
                c = edge_tts.Communicate(seg["say"], VOICE, rate=RATE)
                await c.save(str(out))
                seg["dur"] = dur_of(out)
                key.write_text(say, encoding="utf-8")
                last = None
                break
            except Exception as e:  # noqa: BLE001
                last = e
                await asyncio.sleep(1.2)
        if last is not None:
            raise RuntimeError(f"第 {seg['n']} 段 TTS 失败：{last}")
        print(f"  [tts] {seg['n']:02d} {seg['dur']:.2f}s", flush=True)


def split_cues(text: str, max_len: int = 22) -> list[str]:
    """把一段口播切成适合上屏的小句（保留标点，按长度兜底）。"""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return [""]
    pieces = re.findall(r"[^，。！？；：、,.!?;:]+[，。！？；：、,.!?;:]?", text)
    cues: list[str] = []
    cur = ""
    for piece in pieces:
        piece = piece.strip()
        while piece and len(piece) > max_len:
            if cur:
                cues.append(cur)
                cur = ""
            cues.append(piece[:max_len])
            piece = piece[max_len:]
        if not piece:
            continue
        if cur and len(cur) + len(piece) > max_len:
            cues.append(cur)
            cur = piece
        else:
            cur += piece
    if cur:
        cues.append(cur)
    return cues or [text]


def seg_cues(seg: dict) -> list[tuple[float, float, str]]:
    """按字数比例给一段口播的小句分时间，返回 [(起, 止, 文本), ...]。"""
    d = float(seg.get("dur") or 0.0)
    parts = split_cues(seg.get("say", ""))
    weights = [max(1, len(re.sub(r"[，。！？；：、,.!?;:\s]", "", p))) for p in parts]
    total = sum(weights) or 1
    out: list[tuple[float, float, str]] = []
    t = 0.0
    for i, (part, weight) in enumerate(zip(parts, weights)):
        nxt = d if i == len(parts) - 1 else t + d * weight / total
        out.append((t, nxt, part))
        t = nxt
    return out


def fmt_ass_ts(sec: float) -> str:
    cs = max(0, int(round(float(sec) * 100)))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def write_seg_ass(seg: dict, path: Path) -> None:
    """为一段口播写 ASS 字幕（1920×1080，底部居中，深色描边）。"""
    def clean(t: str) -> str:
        return str(t).replace("\\", "＼").replace("{", "｛").replace("}", "｝").replace("\n", " ")

    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        "PlayResX: 1920",
        "PlayResY: 1080",
        "WrapStyle: 2",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        "Style: Cap,Microsoft YaHei,52,&H00F8F4EA,&H00F8F4EA,&H0012181B,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,140,140,108,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for start, end, text in seg_cues(seg):
        lines.append(
            "Dialogue: 0,{},{},Cap,,0,0,0,,{}".format(fmt_ass_ts(start), fmt_ass_ts(end), clean(text))
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def make_bgm(duration: float, path: Path) -> None:
    """用 numpy 合成一条很轻的和弦铺底，免版权素材、不依赖外部音乐文件。"""
    import wave
    import numpy as np

    sr = 44100
    total = max(1.0, float(duration))
    n = int(round(total * sr))
    mix = np.zeros(n + 4 * sr, dtype=np.float64)
    chords = [
        [130.81, 196.00, 246.94, 329.63],   # Cmaj7
        [110.00, 164.81, 196.00, 261.63],   # Am7
        [87.31, 130.81, 174.61, 220.00],    # Fmaj7
        [98.00, 146.83, 196.00, 246.94],    # G
    ]
    step = 4.0
    length = 5.2
    for i in range(int(np.ceil(total / step)) + 1):
        start = i * step
        if start >= total:
            break
        lt = np.arange(int(length * sr)) / sr
        env = np.minimum(1.0, lt / 1.1) * np.minimum(1.0, np.maximum(0.0, (length - lt) / 1.5))
        env = np.sin(env * np.pi / 2) ** 2
        sig = np.zeros_like(lt)
        for f in chords[i % 4]:
            sig += 0.50 * np.sin(2 * np.pi * f * lt)
            sig += 0.16 * np.sin(2 * np.pi * 2 * f * lt)
            sig += 0.08 * np.sin(2 * np.pi * 3 * f * lt)
        sig *= env * 0.07
        a = int(start * sr)
        b = min(len(mix), a + len(sig))
        mix[a:b] += sig[: b - a]
    mix = mix[:n]
    t = np.arange(n) / sr
    fade = np.minimum(1.0, t / 1.0) * np.minimum(1.0, np.maximum(0.0, total - t) / 2.5)
    mix *= fade
    arr = np.int16(np.clip(mix, -1, 1) * 32767)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.repeat(arr, 2).tobytes())


def build_video(segs: list[dict], slides_dir: Path, audio_dir: Path, out: Path, parts_dir: Path) -> None:
    outdir = parts_dir.parent
    parts = []
    for seg in segs:
        i = seg["n"]
        d = float(seg["dur"])
        part = parts_dir / f"part-{i:02d}.mp4"
        write_seg_ass(seg, parts_dir / f"sub-{i:02d}.ass")
        # 画面缓慢推近（Ken Burns）+ 把这一段的字幕烧进画面
        vf = (
            "scale=3840:2160:flags=lanczos,"
            "zoompan=z='min(zoom+0.00035,1.045)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1920x1080:fps=30,"
            f"subtitles=filename=parts/sub-{i:02d}.ass"
        )
        cmd = [
            FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
            "-loop", "1", "-framerate", "30", "-i", str(slides_dir / f"slide-{i:02d}.png"),
            "-i", str(audio_dir / f"seg-{i:02d}.mp3"),
            "-t", f"{d:.3f}",
            "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
            "-r", "30", "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "2",
            "-shortest", "-movflags", "+faststart", str(part),
        ]
        subprocess.run(cmd, check=True, cwd=str(outdir))
        parts.append(part)
    lst = parts_dir / "concat.txt"
    lst.write_text("\n".join("file '%s'" % p.resolve().as_posix() for p in parts) + "\n", encoding="utf-8")
    raw = parts_dir / "_concat.mp4"
    subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(raw)], check=True)
    bgm = parts_dir / "bgm.wav"
    make_bgm(sum(float(s["dur"]) for s in segs), bgm)
    subprocess.run([
        FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(raw), "-i", str(bgm),
        "-filter_complex",
        "[1:a]volume=0.18[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]",
        "-map", "0:v:0", "-map", "[a]", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
        "-movflags", "+faststart", str(out),
    ], check=True)
    raw.unlink(missing_ok=True)


def fmt_ts(sec: float) -> str:
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_texts(date: str, issue: dict, segs: list[dict], outdir: Path) -> None:
    m = issue["main"]
    # 口播稿
    lines = [f"# 今天干啥 · B 站口播稿 · {date}", "", f"> 主推：{m['name']}（{m.get('kind', '')}）", ""]
    for s in segs:
        lines.append(f"**{s['n']:02d} · {s['kicker']}**")
        lines.append("")
        lines.append(s["say"])
        lines.append("")
    (outdir / "script.md").write_text("\n".join(lines), encoding="utf-8")

    # SRT（小句级时间轴，和画面里烧录的 ASS 字幕同源）
    t = 0.0
    srt = []
    cue_no = 0
    for s in segs:
        for cs, ce, text in seg_cues(s):
            cue_no += 1
            srt += [str(cue_no), f"{fmt_ts(t + cs)} --> {fmt_ts(t + ce)}", text, ""]
        t += float(s["dur"])
    (outdir / f"{date}.srt").write_text("\n".join(srt), encoding="utf-8")

    # 上传文案
    title1 = f"{issue.get('today_line', '')}｜今天推荐：{m['name']}"
    if len(title1) > 80:
        title1 = f"今天推荐：{m['name']}｜{m.get('sell', '')}"
    title2 = f"今天推荐一个能落地的小点子：{m['name']}"
    title3 = f"{m['name']}：{m.get('sell', '')}｜每天一个能落地的点子"
    tags = "#今天干啥 #每天一个能落地的点子 #副业点子 #搞钱思路 #小生意 #小工具"
    up = [
        f"# B站发布文案 · {date}",
        "",
        f"- 视频：`{date}.mp4`（1920x1080）",
        "- 画面：每页缓慢推近的动效 + 小句字幕已烧录 + 很轻的和弦背景音乐",
        "- 封面：`cover.png`（B站推荐 1146x717）；备用 `cover-16x9.png`",
        f"- 字幕：画面里已经烧录了字幕；另附 `{date}.srt` 备用",
        "- 口播稿：`script.md`",
        "",
        "## 标题（三选一）",
        "",
        f"1. {title1}",
        f"2. {title2}",
        f"3. {title3}",
        "",
        "## 简介",
        "",
        f"今天推荐：{m['name']}（{m.get('kind', '')}）",
        "",
        f"{m.get('what', '')}",
        "",
        f"为什么是现在：{m.get('why_now', '')}",
        "",
        "这期是我用今天的公开热榜信号整理出的一个点子，AI 的看法，仅供参考；数字和热度来自热榜，不构成投资建议。",
        "",
        "我是「今天干啥」，每天给你推荐一个今天就能动手的点子。",
        "",
        f"👉 今天这个点子的完整拆解和可直接复制的需求单：{SITE_URL}ideas/{date}-01.html",
        f"👉 网站每天 07:30 更新：{SITE_URL}",
        f"👉 关注我，明天继续：{BILI_URL}",
        "",
        "## 标签",
        "",
        tags,
        "",
        "## 置顶评论（建议直接置顶）",
        "",
        f"今天这个点子的详细拆解、来源和能直接复制的需求单都在这里：{SITE_URL}ideas/{date}-01.html",
        "你最想我明天测评哪一类？评论里说。关注我，每天 07:30 见。",
        "",
    ]
    (outdir / "upload.md").write_text("\n".join(up), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None)
    ap.add_argument("--tts-only", action="store_true")
    args = ap.parse_args()
    date, issue = load_issue(args.date)
    outdir = OUTBASE / date
    slides_dir = outdir / "slides"
    audio_dir = outdir / "audio"
    parts_dir = outdir / "parts"
    for p in (slides_dir, audio_dir, parts_dir):
        p.mkdir(parents=True, exist_ok=True)

    segs = build_segments(issue)
    print(f"[{date}] 主推：{issue['main']['name']} · 共 {len(segs)} 段口播")

    # 1. 稿子 & 画面
    htmls = [slide_html(issue, s) for s in segs]
    render_screens(htmls, slides_dir, outdir / "cover.png")
    print("  [render] 画面与封面已生成", flush=True)

    # 2. 口播
    asyncio.run(tts_all(segs, audio_dir))
    write_texts(date, issue, segs, outdir)

    # 3. 拼视频
    if not args.tts_only:
        print("  [ffmpeg] 拼成片……", flush=True)
        build_video(segs, slides_dir, audio_dir, outdir / f"{date}.mp4", parts_dir)
        d = dur_of(outdir / f"{date}.mp4")
        size = (outdir / f"{date}.mp4").stat().st_size
        print(f"[{date}] 成片 {d:.1f}s · {size/1024/1024:.1f} MB -> {outdir / (date + '.mp4')}")
    print("  目录：", outdir)


if __name__ == "__main__":
    main()
