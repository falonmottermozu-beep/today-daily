# -*- coding: utf-8 -*-
"""今天干啥 · 机会日报

抓今天的热榜信号 -> 挑出值得做的机会 -> 写成一份大白话的《今天干啥》，
同时更新本地网页（site/data.js）。

用法：
    python radar.py                 # 跑今天，出一份新的
    python radar.py --rerender      # 用已有缓存重新渲染（不调模型）
    python radar.py --digest-only   # 只看抓到的信号，不调模型
"""
from __future__ import annotations

import argparse
import datetime as dt
import difflib
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

from sources import build_digest, fetch_all
from build_pages import build_idea_pages

ROOT = Path(__file__).resolve().parent
REPORT_DIR = ROOT / "reports"
STATE_DIR = ROOT / "state"
SITE_DIR = ROOT / "site"
CLOUD_API_BASE = os.environ.get("TODAY_CLOUD_API", "https://today-daily-api.today-daily-falon.workers.dev").rstrip("/")
CLOUD_FEEDBACK = os.environ.get("TODAY_CLOUD_FEEDBACK", "1") != "0"

API_URL = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-chat"

# 这些词不该出现在“复制给AI”的口语 brief 里
_BANNED_IN_BRIEF = ("DSH", "GPT", "总控", "分工", "审查", "验收", "预算", "交付物")

_MAIN_FIELDS = (
    "name", "what", "why_now", "who", "pain", "product", "sell",
    "money", "market", "cost", "time", "tools", "risk", "first_step",
    "competitors", "validate", "brief",
)

_KINDS = ("视频", "小工具", "服务", "小生意", "资料包", "玩法")


def _norm_kind(value) -> str:
    """把模型写的类型归到六种人话类型之一。"""
    s = str(value or "").strip()
    for k in _KINDS:
        if k in s:
            return k
    aliases = (
        ("工具", "小工具"), ("网站", "小工具"), ("插件", "小工具"), ("产品", "小工具"),
        ("内容", "视频"), ("短视频", "视频"), ("视频", "视频"), ("账号", "视频"), ("选题", "视频"),
        ("文章", "视频"), ("栏目", "视频"), ("图文", "视频"),
        ("代做", "服务"), ("咨询", "服务"), ("定制", "服务"), ("陪跑", "服务"),
        ("电商", "小生意"), ("商品", "小生意"), ("摆摊", "小生意"), ("生意", "小生意"),
        ("模板", "资料包"), ("教程", "资料包"), ("清单", "资料包"), ("合集", "资料包"),
        ("活动", "玩法"), ("社群", "玩法"), ("体验", "玩法"), ("挑战", "玩法"),
    )
    for key, val in aliases:
        if key in s:
            return val
    return "其它"


# ------------------------------------------------------------------ 工具
def _api_key() -> str:
    k = (os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    if k:
        return k
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
            v, _ = winreg.QueryValueEx(key, "DEEPSEEK_API_KEY")
            if str(v).strip():
                return str(v).strip()
    except Exception:
        pass
    raise SystemExit("没有找到 DEEPSEEK_API_KEY（环境变量或用户环境变量）")


def _parse_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        pass
    i, j = text.find("{"), text.rfind("}")
    if i >= 0 and j > i:
        return json.loads(text[i:j + 1])
    raise ValueError("模型返回的不是 JSON：" + text[:200])


def call_llm(messages, temperature=0.6, max_tokens=6000) -> str:
    headers = {"Authorization": f"Bearer {_api_key()}", "Content-Type": "application/json"}
    payload = {
        "model": MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    last = None
    for attempt in range(3):
        try:
            r = requests.post(API_URL, headers=headers, json=payload, timeout=300)
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
            content = (r.json()["choices"][0]["message"]["content"] or "").strip()
            if not content:
                raise RuntimeError("模型返回空内容")
            return content
        except Exception as e:  # noqa: BLE001
            last = e
            print(f"  [llm] 第 {attempt + 1} 次失败：{e}", flush=True)
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"模型调用失败：{last}")


def _load_history() -> dict:
    p = STATE_DIR / "history.json"
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _load_feedback() -> list:
    """用户点过的 行/不行（本机 state/feedback.json + 云端 Worker 的投票）。"""
    votes = []
    p = STATE_DIR / "feedback.json"
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            local_votes = data.get("votes") if isinstance(data, dict) else data
            if isinstance(local_votes, list):
                votes.extend(v for v in local_votes if isinstance(v, dict))
        except Exception:
            pass
    if CLOUD_FEEDBACK:
        try:
            resp = requests.get(CLOUD_API_BASE + "/api/feedback", timeout=20)
            data = resp.json()
            if resp.ok and isinstance(data, dict) and data.get("ok") and isinstance(data.get("votes"), list):
                votes.extend(v for v in data["votes"] if isinstance(v, dict))
            else:
                print(f"  [feedback] 云端反馈没读到（HTTP {resp.status_code}），只用本机的。", flush=True)
        except Exception as e:
            print(f"  [feedback] 云端反馈读取失败：{type(e).__name__}: {str(e)[:120]}", flush=True)
    votes.sort(key=lambda v: str(v.get("at") or ""))
    return votes


def _feedback_hint() -> str:
    """把口味压成一段给模型看的提示：哪种形式点过行、哪种点过不行。"""
    votes = _load_feedback()
    if not votes:
        return ""
    likes, dislikes, up_names, down_names = {}, {}, [], []
    for v in votes[-200:]:
        kind = str(v.get("kind") or "").strip() or "其它"
        name = str(v.get("name") or "").strip()
        if v.get("vote") == "up":
            likes[kind] = likes.get(kind, 0) + 1
            if name:
                up_names.append(name)
        elif v.get("vote") == "down":
            dislikes[kind] = dislikes.get(kind, 0) + 1
            if name:
                down_names.append(name)
    if not likes and not dislikes:
        return ""
    bits = ["【老板的真实反馈（最近 200 条）】"]
    if likes:
        bits.append("点过“行”的形式：" + "、".join(f"{k}{n}" for k, n in sorted(likes.items(), key=lambda x: -x[1])) + "。")
    if dislikes:
        bits.append("点过“不行”的形式：" + "、".join(f"{k}{n}" for k, n in sorted(dislikes.items(), key=lambda x: -x[1])) + "。")
    if up_names:
        bits.append("点过“行”的名字（最近几个）：" + "、".join(up_names[-8:]) + "。")
    if down_names:
        bits.append("点过“不行”的名字（最近几个）：" + "、".join(down_names[-8:]) + "。")
    bits.append("同等条件下，多给老板点过“行”的形式和方向一些位置；点过“不行”的形式、以及跟它们很像的换皮方向，少推或不推。别照抄旧名字，也别编理由。")
    return "\n".join(bits)


def _uniq_list(items) -> list:
    seen = set()
    out = []
    for item in items:
        text = str(item or "").strip()
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def _shown_path(date: str) -> Path:
    return STATE_DIR / f"shown-{date}.json"


def _load_shown(date: str) -> dict:
    """今天已经给用户看过的名字和信号编号（“换一批”要避开它们）。"""
    data = {}
    p = _shown_path(date)
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    names = list(data.get("names") or [])
    codes = list(data.get("codes") or [])
    issue_p = STATE_DIR / f"issue-{date}.json"
    if issue_p.exists():
        try:
            issue = json.loads(issue_p.read_text(encoding="utf-8"))
            main = issue.get("main") or {}
            if main.get("name"):
                names.append(main["name"])
            codes += list(main.get("signals") or [])
            for pick in issue.get("picks") or []:
                if pick.get("name"):
                    names.append(pick["name"])
                codes += list(pick.get("signals") or [])
        except Exception:
            pass
    return {"names": _uniq_list(names), "codes": _uniq_list(codes)}


def _save_shown(date: str, shown: dict) -> None:
    STATE_DIR.mkdir(exist_ok=True)
    _shown_path(date).write_text(
        json.dumps({"names": _uniq_list(shown.get("names")), "codes": _uniq_list(shown.get("codes"))},
                   ensure_ascii=False, indent=1),
        encoding="utf-8",
    )


def _norm_name(s) -> str:
    return re.sub(r"[\s·•\-—_：:，,。.!！?？“”\"'']+", "", str(s or "")).lower()


def _match_candidate(candidates: list, name: str):
    target = _norm_name(name)
    if not target:
        return None
    for c in candidates:
        if _norm_name(c.get("name", "")) == target:
            return c
    names = [_norm_name(c.get("name", "")) for c in candidates]
    close = difflib.get_close_matches(target, names, n=1, cutoff=0.6)
    if close:
        return candidates[names.index(close[0])]
    return None


def _clean_candidates(candidates: list, index: dict) -> list:
    """只保留真实存在的信号编号，每个候选最多 3 个。"""
    out = []
    seen_names = set()
    for c in candidates:
        if not isinstance(c, dict) or not str(c.get("name", "")).strip():
            continue
        c = dict(c)
        norm = _norm_name(c.get("name", ""))
        if norm in seen_names:
            continue
        seen_names.add(norm)
        c["kind"] = _norm_kind(c.get("kind"))
        sigs = [str(s).strip() for s in (c.get("signals") or []) if str(s).strip() in index]
        # 去重、保序
        seen = set()
        c["signals"] = [s for s in sigs if not (s in seen or seen.add(s))][:3]
        out.append(c)
    return out


def audit_candidates(candidates: list, index: dict) -> list:
    """让模型逐条核对“信号是否真的支撑这个候选”，砍掉硬凑的编号。"""
    payload = []
    for c in candidates:
        ev = []
        for code in c.get("signals", []):
            it = index.get(code) or {}
            ev.append({
                "code": code,
                "source": it.get("source", ""),
                "title": it.get("title", ""),
                "heat": it.get("heat", ""),
                "summary": (it.get("summary") or "")[:180],
            })
        payload.append({
            "name": c.get("name", ""),
            "what": c.get("what", ""),
            "why_now": c.get("why_now", ""),
            "signals": ev,
        })
    messages = [
        {"role": "system", "content": SYS_AUDIT},
        {"role": "user", "content": json.dumps(payload, ensure_ascii=False, indent=1)},
    ]
    try:
        out = _parse_json(call_llm(messages, temperature=0.0, max_tokens=2500))
        checks = out.get("checks") or []
        keep_by_name = {_norm_name(k.get("name", "")): k for k in checks if isinstance(k, dict)}
    except Exception as e:  # noqa: BLE001
        print(f"  [audit] 证据核对没成功（{e}），沿用初选结果", flush=True)
        return candidates

    audited = []
    for c in candidates:
        c = dict(c)
        orig = list(c.get("signals") or [])
        entry = keep_by_name.get(_norm_name(c.get("name", "")))
        if entry is None:
            new = orig  # 核对没覆盖到的候选，保守沿用
        else:
            keep = [str(s) for s in (entry.get("keep") or [])]
            new = [s for s in orig if s in keep][:2]
            why_new = str(entry.get("why_now") or "").strip()
            if len(new) < len(orig):
                if why_new:
                    c["why_now"] = why_new  # 丢了信号，why_now 也改成只依赖保留信号的版本
                elif not new:
                    c["why_now"] = "今天综合热榜里冒头的方向，暂时没找到能直接对上的单条信号，先当个灵感。"
        dropped = [s for s in orig if s not in new]
        c["signals"] = new
        print(f"  [audit] {c.get('name', '')}：保留 {new or '（无）'}"
              + (f"，丢掉 {dropped}" if dropped else ""), flush=True)
        audited.append(c)
    # 按形式分类时，每一类都要留下足够的点子；没有直接信号的候选也保留，
    # 但会带着空 signals 和上面那句如实说明，不能冒充有证据。
    return audited


def top_up_candidates(candidates: list, index: dict, digest: str, date: str,
                      min_per_kind: int = 3) -> list:
    """补足每类的最低候选数。

    模型有时不会严格按“每种形式各 4 个”输出（例如某类只给 2 个）。在主编
    去重、shown 过滤之前先补到每类至少 min_per_kind 个，后面的同形式补位
    才有货可用，不会因为池子本身短缺而少一类。
    """
    out = list(candidates)
    for round_no in range(2):
        counts = {k: sum(1 for c in out if _norm_kind(c.get("kind")) == k) for k in _KINDS}
        missing = {k: min_per_kind - n for k, n in counts.items() if n < min_per_kind}
        if not missing:
            return out
        have_names = "、".join(str(c.get("name", "")) for c in out)
        need_text = "、".join(f"{k} 还缺 {n} 个" for k, n in missing.items())
        ask = (
            f"日期：{date}\n\n今天的信号：\n{digest}\n\n"
            f"已经有这些候选名字（不要重复，也不要换皮重复它们的方向）：{have_names}\n\n"
            f"现在只补缺：{need_text}。请只输出这些补位候选（总共 {sum(missing.values())} 个），"
            "kind 必须是上面列出的形式，signals 只能用今天的信号编号（宁缺毋滥，可留空）。\n"
            "格式同系统提示：{\"candidates\":[...]}；每个候选的 name/kind/what/why_now/signals/"
            "who/money/effort/mvp/competition/validate 字段都要写全。只输出 JSON。"
        )
        messages = [{"role": "system", "content": SYS_PICK}, {"role": "user", "content": ask}]
        try:
            out_obj = _parse_json(call_llm(messages, temperature=0.6, max_tokens=5000))
            raw = out_obj.get("candidates") or []
        except Exception as e:  # noqa: BLE001
            print(f"  [topup] 第 {round_no + 1} 次补位 JSON 没成：{e}", flush=True)
            continue
        fresh = _clean_candidates(raw, index)
        existing = {_norm_name(c.get("name", "")) for c in out}
        accepted = []
        for c in fresh:
            k = _norm_kind(c.get("kind"))
            nm = _norm_name(c.get("name", ""))
            if k not in missing or nm in existing:
                continue
            accepted.append(c)
            existing.add(nm)
            missing[k] -= 1
            if missing[k] <= 0:
                missing.pop(k, None)
            if not missing:
                break
        if not accepted:
            print(f"  [topup] 第 {round_no + 1} 次没补到需要的分类", flush=True)
            continue
        audited = audit_candidates(accepted, index)
        out.extend(audited)
        print(f"  [topup] 第 {round_no + 1} 次补了 {len(audited)} 个：" +
              " / ".join(f"{_norm_kind(c.get('kind'))}·{c.get('name', '')}" for c in audited), flush=True)
    counts = {k: sum(1 for c in out if _norm_kind(c.get("kind")) == k) for k in _KINDS}
    short = [f"{k} {n}" for k, n in counts.items() if n < min_per_kind]
    if short:
        print(f"  [topup] 补位后仍不足：{' / '.join(short)}", flush=True)
    return out


# ------------------------------------------------------------------ 提示词
SYS_PICK = """你每天帮一个普通人找“今天就能动手干的小机会、能火的方向、能赚钱的小生意”。他手里只有自己，可能再加一两个帮手，没有大团队。热点可能指向一个小工具、一篇内容、一条视频、一项服务、一门小生意、一份资料包，或者一种新玩法。不要只盯着 AI 和软件工具。

你的读者不是程序员，是大白话的老板。不要堆术语，说人话。

判断标准：
- 有苗头：今天或最近两天在冒头（GitHub 暴涨、新品、热榜、热搜、热帖、热门视频都算），或者有人在反复抱怨/求推荐/找替代品。
- 干得了：一个人几天内能做出一个能给别人看、能用或能卖的东西（小工具、内容作品、服务、小生意、资料包、活动玩法都行），不需要大钱、大团队、重运营。
- 有人要：说得出是哪一群人、他们现在被什么卡住，不是“所有人都需要”。最好能顺手涨粉、收钱或者接住今天的热度。
- 要么有用，要么有人看，要么能赚钱：三样里至少占一样。
- 避开大厂：不跟大厂正面撞。
- 是机会不是新闻：要的是热点背后冒出来的需求缺口或可以借的势，不是复述热点本身。

形式要多样，而且要分得开：
- 出 24 个候选，6 种形式各 4 个：视频、小工具、服务、小生意、资料包、玩法。
- 视频类必须真能拍：写清拍什么、怎么拍、给谁看，是具体的视频构思/脚本/画面，不是空泛的“做内容”。其它类也要具体到能当天动手。
- 不要把 24 个写成同一个方向换皮；不要全是 AI 或软件工具。
- kind 必须从这六个里选一个填写：视频、小工具、服务、小生意、资料包、玩法。
  * 视频：短视频、长视频、系列栏目、口播稿/图文，专指可拍可发的视频构思
  * 小工具：小网站、小插件、小 App、自动化脚本
  * 服务：代做、咨询、定制、陪跑
  * 小生意：电商、摆摊、本地小生意、订阅商品
  * 资料包：模板、清单、教程、资料合集
  * 玩法：活动、社群、体验、挑战、新玩法

红线和洁癖：
- 不碰政治、公共事件、灾难、名人八卦、擦边内容、违法犯罪。
- 不做侵权盗版、搬运别人付费内容、爬别人隐私的事。
- 宁可少，不可假。不要编造数据、用户数、收入、竞品情况；信号里没出现的，别当成事实，用“可能/看起来”这样的说法。

输出 JSON，格式：
{"candidates":[{"name":"短名字（不超过 12 字，像个项目名/标题）","kind":"小工具","what":"做什么，一句大白话，不超过 40 字","why_now":"为什么是现在，1-2 句大白话，点到具体信号","signals":["GH1","BL3"],"who":"谁会用到、谁可能掏钱","money":"钱从哪来、怎么收钱，1-2 句","effort":"大概要多久、几个人、花多少钱","mvp":"做出来是什么样，2-3 句具体描述（文章/视频/资料包/服务就写它长什么样）","competition":"别人在做没：信号里看到的同类就点名；没看到就老实写‘还没看到直接对手，要再查’，别编","validate":"最快怎么验证：1 天内能做的一步（发视频/挂链接/问 3 个目标用户）"}]}
给 24 个候选，6 种形式各 4 个，按值得做的程度从高到低排。signals 必须是下面出现过的编号，每条候选 0-3 个，宁缺毋滥，实在没有直接信号可以留空（why_now 里就说清只是方向判断），不要硬凑。只输出 JSON。"""

SYS_AUDIT = """你是严格的“证据核对员”。下面每个候选都带着它挑中的信号（编号 + 来源 + 标题 + 摘要）。你的任务：逐条判断这个信号是不是真的直接支撑这个候选的“为什么是现在”。

判定标准：
- 留：这个信号本身就在讲同一个东西——同类产品在火、同样的 pain 被大量讨论、或者直接给出了这个缺口存在的数据/事实。
- 丢：只是大方向沾边（都叫 AI、都算热点、都是隐私）、只是背景、或者要绕好几步才扯得上。拿不准就丢，宁缺毋滥。
- 每条候选只留 0-2 条最直接的信号。一个候选最多留 2 条。
- 只能从该候选自己列的编号里保留，不能新增别的编号；不要改候选的名字。

- 顺手把每条候选的 why_now 改到只用保留下来的信号就能讲通：原来提到了被丢掉的信号的内容（哪怕没提编号），必须重写成不依赖它的版本；没被丢的可以照原样。why_now 只用 1-2 句大白话，不要提被丢掉的信号，不要编数字。keep 为空时 why_now 写空字符串。

输出 JSON：
{"checks":[{"name":"候选名（照抄）","keep":["PH1"],"why_now":"只基于保留下来的信号，用1-2句大白话说明为什么是现在"},{"name":"另一个候选","keep":[],"why_now":""}]}
每条候选都要出现，顺序一致；keep 可以是空数组。只输出 JSON。"""

SYS_WRITE = """你把今天的候选写成一份给老板看的《今天干啥》。读者不是程序员，不懂 AI 术语。你写的每个字都要让他一眼看懂：今天做这个，为什么现在能火，钱从哪来，做成什么样，要花多少、多久；最后给他一段能原样粘给 AI 助手的话。

从今天的候选里定 1 个主推。主推必须从 signals 非空的候选里选（没有信号的候选只能当灵感，不能当主推）。主推选：今天信号最硬、最容易做出能发布的东西、最可能有人要、最可能赚到钱或火起来的那个。其余候选会按形式整理成其它灵感，你不用改写它们；仍照格式写 2 个备选即可。

输出 JSON，格式（字段名照抄）：
{
 "today_line":"今天最想说的一句话，30 字以内，口语",
 "main":{
   "name":"主推名字（和候选一致，不超过 12 字）",
   "what":"做什么，一句大白话，不超过 45 字",
   "why_now":"为什么现在能火：2-3 句大白话，说清今天的信号说明了什么，不要写 GH1 这类编号",
   "signals":["GH1","GH5"],
   "who":"给谁用：具体的一群人，不要写‘所有人’",
   "pain":"他们现在卡在哪、有多难受：1-2 句大白话",
   "product":"做出来是什么样：2-3 句具体描述，像给朋友讲",
   "sell":"一句最抓人的卖点，不超过 20 字，不要带引号",
   "money":"钱从哪来：谁付钱、怎么收，2-3 句大白话",
   "market":"市场有多大：1-2 句。没有可靠数字就直接说‘没查到具体规模’，不要编数字",
   "cost":"要花多少钱：1 句大白话（比如基本不花钱；别乱写数字）",
   "time":"多久能做出来：写‘约 X 天’",
   "tools":"要什么工具、要几个人：1 句大白话",
   "risk":"最大的坑或不确定在哪：1 句大白话",
   "first_step":"如果现在就开始，第一步先干啥：1 句大白话",
   "competitors":"别人在做没：从候选/信号里看到的同类就点名；没看到就老实写‘还没看到直接对手，要再查’，别编",
   "validate":"最快怎么验证：1 天内能做的一步，比如先发一条内容看有没有人问、先挂个链接/收个定金、先给 3 个目标用户看",
   "brief":"一段要原样粘给AI的话"
 },
 "backups":[
   {"name":"备选名","line":"一句大白话：做什么 + 为什么值得看（不超过 50 字）"},
   {"name":"备选名","line":"一句大白话：做什么 + 为什么值得看"}
 ]
}

重要规则：
- main.name 必须和某个候选的 name 一模一样；main.signals 必须原样抄该候选的 signals，不要自己改。
- 只使用候选和信号里有的信息。不知道的数字（用户数、收入、市场规模、竞品名字）不要编；可以说“看起来/可能/没查到具体数字”。why_now 只复述候选 why_now 和 signals 里明确写出的事实，不要从别处补料、不要写候选没提的来源。
- competitors 和 validate 要单独写，不能只重复前面的话：查不到对手就直说“还没看到直接对手，要再查”；第一步验证要具体到今天/明天就能做的一件小事。
- 说人话：少用术语，不用“赋能、闭环、抓手、护城河、颠覆”这种空词。句子短，直接。
- 不要提团队分工：不要写“让 DSH 做/GPT 审查/谁来干”之类的话（brief 里更不能写）。老板已经和AI谈好了。

brief 的写法（最重要）：
- 像老板平时发微信：口语、短句、直接。一段，2-4 句，80-130 字。
- 开头直接叫名字：“AI，帮我做一个……”。
- 说清楚：做什么东西、大概什么样、先做哪块；可以带半句背景（为什么现在）；结尾像“做好给我看，我来发布。”
- 不要出现这些词：DSH、GPT、总控、分工、审查、验收、预算、交付物。
- 不要列清单、不用标题/编号/字段名/括号占位。
- 就像老板发的一条微信消息。

只输出 JSON。"""


SYS_PICKS = """你要给《今天干啥》的“今天还有这些也能干”写口语邀请。
下面每个候选都已经过了证据核对。主推已经另选，不要重复主推。你要给每个候选写一小段可以直接粘给AI的话（brief）。

写法：
- 开头直接叫名字：AI，帮我做…… / 帮我写…… / 帮我开个…… / 帮我整理……，跟着这个点子的形式来，不要都写“做一个工具”。
- 像老板发微信：口语、短句、一段，2-4 句；说清做什么、先做哪块或做成什么样，可以带半句为什么是现在；结尾像“做好给我看，我来发布。”
- 60-120 字左右，不列清单，不用标题/编号/字段名/括号占位。
- 不要出现这些词：DSH、GPT、总控、分工、审查、验收、预算、交付物。
- 只用候选里有的信息，不编数字，不提候选没提的来源。

输出 JSON，每个候选都要出现，顺序一致：{"picks":[{"name":"候选名（照抄）","brief":"..."}]}。只输出 JSON。"""


SYS_CURATE = """你是《今天干啥》的挑剔主编。下面这些候选是今天从热榜里初挑出来的，可能有重复换皮、凑数、不够硬的。请你来把质量关。

对每个候选给一个 0-100 的“值得做指数”，四件事都算：
- 是否有真实信号/需求苗头（没有信号的，最多 70 分）；
- 一个人几天内能不能做出能看、能用、能卖的东西（要花大钱、大团队或很久的扣分）；
- 谁掏钱、为什么现在愿意掏，讲不讲得清；
- 是不是跟别人重复换皮、是不是只是新闻、太泛。

去重：
- 同一个需求、同一个人群、同一个故事换个名字的，只留最好的那一个；
- 删掉明显凑数的、同质化严重的、泛泛而谈的；
- 每种形式（视频/小工具/服务/小生意/资料包/玩法）都要留 3-4 个（含之后可能当主推的那个），总数 18-24 个；先按质量和去重来挑，但不要把某一类删到只剩一两个；如果某类本来就够 3 个真实候选，就从中留 3 个最好的补上。
- 视频类要真能拍的画面/脚本才算，泛泛的“做自媒体”低分或删掉。
- 只能从候选里保留，名字必须照抄，不能改名，不能造新候选。

输出 JSON：{"kept":[{"name":"候选名照抄","score":88,"reason":"一句人话理由"}],"dropped":["被删的候选名"]}。kept 按分数从高到低排。只输出 JSON。"""


# ------------------------------------------------------------------ 生成
def _history_note(history: dict) -> str:
    if not history:
        return "（无）"
    lines = []
    for d in sorted(history)[-7:]:
        h = history[d]
        prior = h.get("picks") or h.get("backups") or []
        lines.append(f"{d}：主推 {h.get('main', '')}；其它 {'、'.join(str(x) for x in prior)}")
    return "\n".join(lines)


def _last_check(final, candidates, index) -> list:
    """检查定稿 JSON；返回问题列表（空 = 合格）。会顺手修正 brief 前缀。"""
    errors = []
    m = final.get("main")
    if not isinstance(m, dict):
        return ["main 不是对象"]
    for f in _MAIN_FIELDS:
        if not isinstance(m.get(f), str) or not m.get(f).strip():
            errors.append("main." + f + " 为空")
    cand = _match_candidate(candidates, m.get("name", ""))
    if not cand:
        errors.append("main.name 必须和候选之一完全一致（现在是：" + str(m.get("name", "")) + "）")
    elif not cand.get("signals"):
        errors.append("主推候选没有可用的真实信号编号")
    brief = str(m.get("brief") or "").strip()
    bad = [w for w in _BANNED_IN_BRIEF if w.lower() in brief.lower()]
    if bad:
        errors.append("brief 里出现了不该出现的词：" + "、".join(bad))
    backups = final.get("backups")
    if not isinstance(backups, list) or len(backups) < 2:
        errors.append("backups 必须有两个")
    else:
        for i, b in enumerate(backups[:2], 1):
            if not isinstance(b, dict) or not str(b.get("name", "")).strip() or not str(b.get("line", "")).strip():
                errors.append(f"第 {i} 个备选缺 name 或 line")
    return errors


def _finalize(final: dict, candidates: list) -> dict:
    """补齐/规范最终稿。调用前必须已通过 _last_check。"""
    m = final["main"]
    for f in _MAIN_FIELDS:
        m[f] = str(m[f]).strip()
    if not m["brief"].lstrip().startswith("AI"):
        m["brief"] = "AI，" + m["brief"].lstrip()
    cand = _match_candidate(candidates, m.get("name", ""))
    # 以候选的真实信号为准（模型有时会改写）
    m["signals"] = list(cand.get("signals") or [])[:3]
    m["kind"] = _norm_kind(cand.get("kind"))
    m["score"] = int(cand.get("score") or 0)
    m["score_reason"] = str(cand.get("score_reason") or "").strip()
    final["backups"] = [
        {"name": str(b.get("name", "")).strip(), "line": str(b.get("line", "")).strip()}
        for b in final.get("backups", [])[:2]
    ]
    final["today_line"] = str(final.get("today_line", "")).strip()
    return final


def _valid_pick_brief(brief: str) -> bool:
    s = str(brief or "").strip()
    if len(s) < 20:
        return False
    return not any(w.lower() in s.lower() for w in _BANNED_IN_BRIEF)


def _fallback_pick_brief(cand: dict) -> str:
    name = str(cand.get("name") or "").strip()
    what = str(cand.get("what") or "").strip().rstrip("。")
    s = f"AI，帮我做「{name}」。{what}。先做个最小版本，做好给我看，我来发布。"
    if not _valid_pick_brief(s):
        s = f"AI，帮我做一个「{name}」。先做个最小版本，做好给我看，我来发布。"
    return s


def curate_candidates(candidates: list) -> list:
    """主编打分 + 去重：给每个候选 0-100 分，删掉换皮/凑数项。失败退回原候选。"""
    orig = [dict(c) for c in candidates if isinstance(c, dict)]
    if not orig:
        return []
    keys = ("name", "kind", "what", "why_now", "who", "money", "effort", "mvp", "signals")
    packed = [{k: c.get(k, "") for k in keys} for c in orig]
    user = ("候选：\n" + json.dumps(packed, ensure_ascii=False, indent=1)
            + "\n\n请给每个候选打分、去重，只输出约定 JSON。")
    fb = _feedback_hint()
    if fb:
        user += "\n\n" + fb
    messages = [{"role": "system", "content": SYS_CURATE}, {"role": "user", "content": user}]
    for attempt in range(2):
        try:
            out = _parse_json(call_llm(messages, temperature=0.2, max_tokens=4000))
            kept = out.get("kept") if isinstance(out, dict) else None
            if not isinstance(kept, list) or not kept:
                raise ValueError("kept 为空")
            result, used = [], set()
            for item in kept:
                if not isinstance(item, dict):
                    continue
                c = _match_candidate(orig, item.get("name", ""))
                if not c:
                    continue
                nm = _norm_name(c.get("name", ""))
                if nm in used:
                    continue
                try:
                    sc = int(float(item.get("score", 0)))
                except Exception:  # noqa: BLE001
                    sc = 0
                cc = dict(c)
                cc["score"] = max(0, min(100, sc))
                cc["score_reason"] = str(item.get("reason") or "").strip()
                result.append(cc)
                used.add(nm)
            if len(result) < 6:
                raise ValueError(f"只留下 {len(result)} 个候选")
            # 每种形式至少有 3 个候选（主推 1 个 + 其它至少 2 个），不够就从
            # 同一形式里被主编删掉的候补中按信号数补进来，且只补到 3 个为止。
            for k in _KINDS:
                have = sum(1 for c in result if _norm_kind(c.get("kind")) == k)
                if have >= 3:
                    continue
                pool = sorted(
                    (c for c in orig if _norm_kind(c.get("kind")) == k
                     and _norm_name(c.get("name", "")) not in used),
                    key=lambda x: -min(95, 55 + 8 * min(len(x.get("signals") or []), 3)),
                )
                for c in pool[: 3 - have]:
                    cc = dict(c)
                    cc["score"] = min(95, 55 + 8 * min(len(cc.get("signals") or []), 3))
                    cc["score_reason"] = "同类补位：这一形式能留的太少，按信号数补入，还得再挑"
                    result.append(cc)
                    used.add(_norm_name(c.get("name", "")))
            result.sort(key=lambda c: -int(c.get("score") or 0))
            return result
        except Exception as e:  # noqa: BLE001
            print(f"  [curate] 第 {attempt + 1} 次没成功：{e}", flush=True)
    print("  [curate] 打分去重没成功，退回原候选", flush=True)
    out = []
    for c in orig:
        cc = dict(c)
        cc.setdefault("score", min(95, 55 + 8 * min(len(cc.get("signals") or []), 3)))
        cc.setdefault("score_reason", "按直接信号多少粗排")
        out.append(cc)
    return out


def write_picks(candidates: list, main_name: str, date: str) -> list:
    """给主推之外的所有候选各写一段可直接粘给AI的 brief。"""
    main_norm = _norm_name(main_name)
    others = [c for c in candidates if _norm_name(c.get("name", "")) != main_norm][:30]
    if not others:
        return []
    packed = [{k: c.get(k, "") for k in ("name", "kind", "what", "why_now", "who", "money", "effort", "mvp")}
              for c in others]
    user = (f"日期：{date}\n\n候选：\n{json.dumps(packed, ensure_ascii=False, indent=1)}\n\n"
            f"请为这 {len(packed)} 个候选各写一段 brief，输出 JSON。")
    messages = [{"role": "system", "content": SYS_PICKS}, {"role": "user", "content": user}]
    got = {}
    for attempt in range(2):
        try:
            out = _parse_json(call_llm(messages, temperature=0.6, max_tokens=8000))
            for item in (out.get("picks") or []):
                if not isinstance(item, dict):
                    continue
                c = _match_candidate(others, item.get("name", ""))
                if not c:
                    continue
                br = str(item.get("brief") or "").strip()
                if not br.startswith("AI"):
                    br = "AI，" + br
                if _valid_pick_brief(br):
                    got[_norm_name(c.get("name", ""))] = br
            if len(got) == len(others):
                break
            print(f"  [picks] 第 {attempt + 1} 次只写好 {len(got)}/{len(others)} 段", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"  [picks] 写邀请没成功（{e}）", flush=True)
    picks = []
    for c in others:
        brief = got.get(_norm_name(c.get("name", ""))) or _fallback_pick_brief(c)
        picks.append({
            "name": str(c.get("name") or "").strip(),
            "kind": _norm_kind(c.get("kind")),
            "what": str(c.get("what") or "").strip(),
            "why_now": str(c.get("why_now") or "").strip(),
            "signals": list(c.get("signals") or []),
            "who": str(c.get("who") or "").strip(),
            "money": str(c.get("money") or "").strip(),
            "effort": str(c.get("effort") or "").strip(),
            "mvp": str(c.get("mvp") or "").strip(),
            "competition": str(c.get("competition") or "").strip(),
            "validate": str(c.get("validate") or "").strip(),
            "score": int(c.get("score") or 0),
            "score_reason": str(c.get("score_reason") or "").strip(),
            "brief": brief,
        })
    print(f"[{date}] 另外 {len(picks)} 件灵感：" + " / ".join(p["name"] for p in picks), flush=True)
    return picks


def generate(date: str, digest_only: bool = False):
    print(f"[{date}] 抓取热榜信号源……", flush=True)
    payload = fetch_all()
    digest, index, total = build_digest(payload)
    STATE_DIR.mkdir(exist_ok=True)
    (STATE_DIR / f"raw-{date}.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    stats = " · ".join(f"{k} {len(v['items'])}" for k, v in payload["sources"].items())
    print(f"[{date}] 共 {total} 条信号；{stats}", flush=True)
    if payload["errors"]:
        print(f"[{date}] 失败源：{payload['errors']}", flush=True)

    if digest_only:
        print(digest)
        return None

    history = _load_history()
    hist_note = _history_note({d: h for d, h in history.items() if d != date})
    shown = _load_shown(date)
    shown_names = "、".join(shown["names"]) if shown["names"] else "（无）"
    shown_codes = "、".join(shown["codes"]) if shown["codes"] else "（无）"

    # 第一步：初选 8 个候选
    print(f"[{date}] 让模型初选候选……", flush=True)
    user1 = (f"日期：{date}\n\n今天的信号：\n{digest}\n\n"
             f"过去已经推荐过（今天别重复推这些）：\n{hist_note}\n\n请按约定格式输出 24 个候选的 JSON（6 种形式各 4 个）。")
    if shown["names"] or shown["codes"]:
        user1 = (f"日期：{date}\n\n今天的信号：\n{digest}\n\n"
                 f"过去已经推荐过（今天别重复推这些）：\n{hist_note}\n\n"
                 f"注意：下面是今天已经给用户看过的内容，这一次是“换一批”。\n"
                 f"已经推过的名字：{shown_names}\n已经用过的信号编号：{shown_codes}\n"
                 f"请不要重复上面的名字，不要换个说法重复同一个方向，也不要用上面这些信号编号；"
                 f"请从其余信号里找全新的机会。\n\n请按约定格式输出 24 个候选的 JSON（6 种形式各 4 个）。")
    feedback_note = _feedback_hint()
    if feedback_note:
        user1 += "\n\n" + feedback_note
    # 24 个候选现在还要写 competition/validate，输出更长：5000 会被截断成非法 JSON。
    # JSON 坏了、或被清理掉重复名字后少于 12 个，都再让模型出一次。
    candidates = []
    for pick_try in range(3):
        t1 = call_llm([{"role": "system", "content": SYS_PICK}, {"role": "user", "content": user1}],
                      temperature=0.7 if pick_try == 0 else 0.5, max_tokens=8000)
        try:
            cand = _parse_json(t1)
        except Exception as e:  # noqa: BLE001
            print(f"[{date}] 初选 JSON 解析失败（{e}），再试一次……", flush=True)
            user1 += "\n\n只输出合法 JSON 对象；不要省略字段，不要输出解释文字。"
            continue
        raw_candidates = cand.get("candidates") or []
        if not isinstance(raw_candidates, list) or len(raw_candidates) < 12:
            print(f"[{date}] 初选只给了 {len(raw_candidates) if isinstance(raw_candidates, list) else '?'} 个候选，再试一次……", flush=True)
            user1 += "\n\n上次候选不够。请重新完整输出 24 个候选的 JSON（6 种形式各 4 个）。"
            continue
        candidates = _clean_candidates(raw_candidates, index)
        if len(candidates) >= 12:
            break
        print(f"[{date}] 清理掉重名后只剩 {len(candidates)} 个候选，再试一次……", flush=True)
        user1 += (f"\n\n上一轮清理重名后只剩 {len(candidates)} 个不重复候选（少于 12 个）。"
                  "请重新输出 24 个候选（6 种形式各 4 个），名字必须互不相同，不要重复。")
    if len(candidates) < 12:
        raise RuntimeError("初选三轮都少于 12 个有效候选")
    print(f"[{date}] 初选得到 {len(candidates)} 个候选：" +
          " / ".join(str(c.get("name", "")) for c in candidates), flush=True)
    print(f"[{date}] 让模型核对每个候选的信号是否对得上……", flush=True)
    candidates = audit_candidates(candidates, index)
    candidates = top_up_candidates(candidates, index, digest, date)
    counts = {k: sum(1 for c in candidates if _norm_kind(c.get("kind")) == k) for k in _KINDS}
    print(f"[{date}] 按形式分布：" +
          " / ".join(f"{k} {n}" for k, n in counts.items()), flush=True)
    missing = [k for k, n in counts.items() if n < 3]
    if missing:
        print(f"[{date}] 注意：这些形式候选不足 3 个：{'、'.join(missing)}", flush=True)
    if shown["names"] or shown["codes"]:
        seen_names = {_norm_name(n) for n in shown["names"]}
        used_codes = set(shown["codes"])
        fresh = [c for c in candidates
                 if _norm_name(c.get("name", "")) not in seen_names
                 and not (set(c.get("signals") or []) & used_codes)]
        fresh_counts = {k: sum(1 for c in fresh if _norm_kind(c.get("kind")) == k) for k in _KINDS}
        if fresh:
            # 全新候选优先；不够每类 3 个时，用同一类里初选剩下的补位，保证六类都有。
            picked = list(fresh)
            backfilled = 0
            for k in _KINDS:
                have = sum(1 for c in picked if _norm_kind(c.get("kind")) == k)
                if have < 3:
                    names_have = {_norm_name(p.get("name", "")) for p in picked}
                    extras = [c for c in candidates
                              if _norm_kind(c.get("kind")) == k
                              and _norm_name(c.get("name", "")) not in names_have]
                    for c in extras[: 3 - have]:
                        picked.append(c)
                        backfilled += 1
            picked_counts = {k: sum(1 for c in picked if _norm_kind(c.get("kind")) == k) for k in _KINDS}
            if len(picked) >= 6 and all(n >= 1 for n in picked_counts.values()):
                print(f"[{date}] 换一批：{len(fresh)} 个全新 + {backfilled} 个同形式补位"
                      f"（{picked_counts}）", flush=True)
                candidates = picked
            else:
                print(f"[{date}] 换一批的候选不全，仍用初选结果", flush=True)
        else:
            print(f"[{date}] 换一批没有找到全新候选，仍用初选结果（信号重复）", flush=True)

    # 第二步：主编打分、去重，宁缺毋滥
    print(f"[{date}] 让主编给候选打分、去重……", flush=True)
    candidates = curate_candidates(candidates)
    print(f"[{date}] 主编精选 {len(candidates)} 个：" +
          " / ".join(f"{_norm_kind(c.get('kind'))}·{c.get('name', '')}({c.get('score', '?')})" for c in candidates), flush=True)

    # 第三步：定稿 + 写日报和复制区
    print(f"[{date}] 让模型定主推、写日报和复制区……", flush=True)
    messages = [
        {"role": "system", "content": SYS_WRITE},
        {"role": "user", "content": f"日期：{date}\n\n候选：\n{json.dumps(candidates, ensure_ascii=False, indent=1)}\n\n请写今天的《今天干啥》JSON。"},
    ]
    final = None
    last_errors = []
    for attempt in range(3):
        t2 = call_llm(messages, temperature=0.5, max_tokens=3500)
        try:
            final = _parse_json(t2)
        except Exception as e:  # noqa: BLE001
            last_errors = [f"JSON 解析失败：{e}"]
            print(f"[{date}] 第 {attempt + 1} 版不合格：{last_errors[0]}，重写", flush=True)
            messages += [{"role": "assistant", "content": t2},
                         {"role": "user", "content": "你上一版不是合法 JSON。请只输出合法 JSON 对象，字段照约定写全。"}]
            final = None
            continue
        errors = _last_check(final, candidates, index)
        if not errors:
            break
        last_errors = errors
        print(f"[{date}] 第 {attempt + 1} 版不合格：{'；'.join(errors)}，重写", flush=True)
        messages += [
            {"role": "assistant", "content": t2},
            {"role": "user", "content": "上一版有这些问题：" + "；".join(errors) +
                                           "。请按原格式重新输出完整 JSON，把所有字段写全（尤其 main 的每个字段）。"},
        ]
        final = None
    if not final:
        raise RuntimeError("三次生成都没过检查：" + "；".join(last_errors))

    final = _finalize(final, candidates)
    if not final.get("today_line"):
        final["today_line"] = final["main"]["what"]
    print(f"[{date}] 给其它候选写可复制的邀请……", flush=True)
    final["picks"] = write_picks(candidates, final["main"]["name"], date)

    shown["names"] = _uniq_list(shown["names"] + [final["main"]["name"]]
                                + [p.get("name", "") for p in final.get("picks", [])])
    shown["codes"] = _uniq_list(shown["codes"] + list(final["main"].get("signals") or [])
                                + [s for p in final.get("picks", []) for s in (p.get("signals") or [])])
    _save_shown(date, shown)

    (STATE_DIR / f"llm-{date}.json").write_text(
        json.dumps({"candidates": candidates, "final": final}, ensure_ascii=False, indent=1), encoding="utf-8")

    issue = build_issue(date, final, payload, total)
    (STATE_DIR / f"issue-{date}.json").write_text(
        json.dumps(issue, ensure_ascii=False, indent=1), encoding="utf-8")

    m = final["main"]
    history[date] = {"main": m.get("name", ""),
                     "picks": [p.get("name", "") for p in final.get("picks", [])]}
    (STATE_DIR / "history.json").write_text(
        json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")

    report = render(date, final, payload, total)
    out = write_report(date, report)
    rebuild_site_data()
    print(f"[{date}] 日报已写入 {out}；网页数据已更新 {SITE_DIR / 'data.js'}", flush=True)
    return out


# ------------------------------------------------------------------ 网页数据
_WEEKDAYS = "一二三四五六日"


def _weekday(date: str) -> str:
    try:
        return "星期" + _WEEKDAYS[dt.date.fromisoformat(date).weekday()]
    except Exception:
        return ""


def build_issue(date: str, final: dict, payload: dict, total: int) -> dict:
    """把最终稿变成网页要用的那一份数据（带信号出处）。"""
    m = final["main"]
    _, index, _ = build_digest(payload)

    def _evidence(codes) -> list:
        out = []
        for code in codes or []:
            it = index.get(code)
            if not it:
                continue
            out.append({
                "code": code,
                "source": it.get("source", ""),
                "title": it.get("title", ""),
                "heat": it.get("heat", ""),
                "url": it.get("url", ""),
            })
        return out

    main = {k: m.get(k, "") for k in _MAIN_FIELDS}
    main["kind"] = _norm_kind(m.get("kind"))
    main["signals"] = list(m.get("signals", []))
    main["evidence"] = _evidence(m.get("signals", []))
    main["score"] = int(m.get("score") or 0)
    main["score_reason"] = str(m.get("score_reason") or "").strip()
    picks = []
    for p in final.get("picks", []) or []:
        p = p if isinstance(p, dict) else {}
        picks.append({
            "name": str(p.get("name") or "").strip(),
            "kind": _norm_kind(p.get("kind")),
            "what": str(p.get("what") or "").strip(),
            "why_now": str(p.get("why_now") or "").strip(),
            "signals": list(p.get("signals") or []),
            "who": str(p.get("who") or "").strip(),
            "money": str(p.get("money") or "").strip(),
            "effort": str(p.get("effort") or "").strip(),
            "mvp": str(p.get("mvp") or "").strip(),
            "competition": str(p.get("competition") or "").strip(),
            "validate": str(p.get("validate") or "").strip(),
            "score": int(p.get("score") or 0),
            "score_reason": str(p.get("score_reason") or "").strip(),
            "brief": str(p.get("brief") or "").strip(),
            "evidence": _evidence(p.get("signals", [])),
        })
    return {
        "date": date,
        "weekday": _weekday(date),
        "today_line": final.get("today_line", ""),
        "main": main,
        "picks": picks,
        "backups": final.get("backups", []),
        "stats": {"total": total, "sources": len(payload.get("sources", {}))},
    }


def rebuild_site_data():
    """从 state/issue-*.json 汇总生成 site/data.js 和 site/data.json。"""
    SITE_DIR.mkdir(exist_ok=True)
    issues = []
    for p in sorted(STATE_DIR.glob("issue-*.json")):
        try:
            issues.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            pass
    issues.sort(key=lambda x: x.get("date", ""), reverse=True)
    data = {"latest": issues[0]["date"] if issues else "", "issues": issues}
    (SITE_DIR / "data.js").write_text(
        "window.TODAY_DATA = " + json.dumps(data, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    (SITE_DIR / "data.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    # 每个点子一个可被搜索引擎收录的独立静态页 + sitemap.xml / robots.txt
    build_idea_pages(data)
    return data


# ------------------------------------------------------------------ Markdown 日报
def render(date: str, final: dict, payload: dict, total: int) -> str:
    m = final["main"]
    labels = list(payload["sources"].keys())
    _, index, _ = build_digest(payload)
    L = [
        f"# 今天干啥 · {date}", "",
        f"> {str(final.get('today_line', '')).strip()}", "",
        f"## 今天做这个：{str(m.get('name', '')).strip()}", "",
        str(m.get("what", "")).strip(), "",
        f"**一句卖点**：{str(m.get('sell', '')).strip()}", "",
        "## 为什么现在能火", "",
        str(m.get("why_now", "")).strip(), "",
    ]
    for code in m.get("signals", []):
        it = index.get(code)
        if it:
            L.append(f"- [{it.get('source', '')}] {it.get('title', '')}"
                     + (f"（{it.get('heat', '')}）" if it.get("heat") else "")
                     + f" {it.get('url', '')}")
    L += [
        "", "## 钱从哪来", "",
        f"- **给谁用**：{str(m.get('who', '')).strip()}",
        f"- **他们卡在哪**：{str(m.get('pain', '')).strip()}",
        f"- **怎么收钱**：{str(m.get('money', '')).strip()}",
        f"- **市场多大**：{str(m.get('market', '')).strip()}", "",
        "## 做成啥样", "",
        str(m.get("product", "")).strip(), "",
        "## 要花多少、多久", "",
        f"- **要花多少钱**：{str(m.get('cost', '')).strip()}",
        f"- **多久能出来**：{str(m.get('time', '')).strip()}",
        f"- **要什么**：{str(m.get('tools', '')).strip()}",
        f"- **最大的坑**：{str(m.get('risk', '')).strip()}",
        f"- **第一步**：{str(m.get('first_step', '')).strip()}", "",
        "## 复制这一段，粘给AI", "",
        "```text", str(m.get("brief", "")).strip(), "```", "",
    ]
    picks = final.get("picks") or []
    if picks:
        L += ["## 今天还有这些也能干", ""]
        for i, p in enumerate(picks, 1):
            p = p if isinstance(p, dict) else {}
            L += [
                f"### {i}. {str(p.get('name', '')).strip()}（{_norm_kind(p.get('kind'))}）", "",
                str(p.get("what", "")).strip(), "",
                f"- **为什么是现在**：{str(p.get('why_now', '')).strip()}",
                f"- **给谁用**：{str(p.get('who', '')).strip()}",
                f"- **钱从哪来**：{str(p.get('money', '')).strip()}",
                f"- **要多久、做成啥样**：{str(p.get('effort', '')).strip()} {str(p.get('mvp', '')).strip()}",
                "", "```text", str(p.get("brief", "")).strip(), "```", "",
            ]
    else:
        L += ["## 备选", ""]
        for i, b in enumerate(final.get("backups", [])[:2], 1):
            L.append(f"{i}. **{str(b.get('name', '')).strip()}**：{str(b.get('line', '')).strip()}")
    L += ["", "---", "",
          f"*今天看了 {len(labels)} 个地方的热榜，共 {total} 条信号。热度和数字来自公开榜单，"
          "机会判断是 AI 的看法，没有逐条核实。*", ""]
    return "\n".join(L)


def write_report(date: str, report: str) -> Path:
    REPORT_DIR.mkdir(exist_ok=True)
    out = REPORT_DIR / f"{date}.md"
    out.write_text(report, encoding="utf-8")
    (REPORT_DIR / "latest.md").write_text(report, encoding="utf-8")
    return out


def rerender(date: str) -> Path:
    raw = json.loads((STATE_DIR / f"raw-{date}.json").read_text(encoding="utf-8"))
    llm = json.loads((STATE_DIR / f"llm-{date}.json").read_text(encoding="utf-8"))
    _, _, total = build_digest(raw)
    final = llm["final"]
    report = render(date, final, raw, total)
    out = write_report(date, report)
    issue = build_issue(date, final, raw, total)
    (STATE_DIR / f"issue-{date}.json").write_text(
        json.dumps(issue, ensure_ascii=False, indent=1), encoding="utf-8")
    rebuild_site_data()
    print(f"[{date}] 已用缓存重渲染 {out}，网页数据已更新", flush=True)
    return out


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--digest-only", action="store_true")
    ap.add_argument("--rerender", action="store_true")
    args = ap.parse_args()
    if args.rerender:
        rerender(args.date)
    else:
        generate(args.date, digest_only=args.digest_only)


if __name__ == "__main__":
    main()
