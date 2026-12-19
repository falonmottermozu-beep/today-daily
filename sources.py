# -*- coding: utf-8 -*-
"""机会雷达 · 信号源抓取。

每个 fetcher 返回一个 list[dict]：{title, url, heat, summary}
fetch_all() 把所有源并发跑一遍，失败的源记到 errors，不影响其它源。
"""
from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor

import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
_session = requests.Session()
_session.headers.update({"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"})
TIMEOUT = 25


def _get(url, **kw):
    r = _session.get(url, timeout=TIMEOUT, **kw)
    r.raise_for_status()
    return r


def _clean(text):
    if not text:
        return ""
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _local(tag):
    return tag.rsplit("}", 1)[-1]


# ------------------------------------------------------------------ 各源
def fetch_hn():
    ids = _get("https://hacker-news.firebaseio.com/v0/topstories.json").json()[:30]

    def one(i):
        try:
            return _get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json").json()
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=8) as ex:
        items = [x for x in ex.map(one, ids) if x and x.get("title")]
    out = []
    for it in items:
        url = it.get("url") or f"https://news.ycombinator.com/item?id={it.get('id')}"
        out.append({
            "title": it["title"],
            "url": url,
            "heat": f"{it.get('score', 0)} 分 · {it.get('descendants', 0)} 评论",
            "summary": f"Hacker News · by {it.get('by', '')}",
            "_rank": it.get("score", 0),
        })
    out.sort(key=lambda x: -x["_rank"])
    return out


def fetch_hn_show():
    ids = _get("https://hacker-news.firebaseio.com/v0/showstories.json").json()[:20]

    def one(i):
        try:
            return _get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json").json()
        except Exception:
            return None

    with ThreadPoolExecutor(max_workers=8) as ex:
        items = [x for x in ex.map(one, ids) if x and x.get("title")]
    out = []
    for it in items:
        out.append({
            "title": it["title"],
            "url": it.get("url") or f"https://news.ycombinator.com/item?id={it.get('id')}",
            "heat": f"{it.get('score', 0)} 分 · {it.get('descendants', 0)} 评论",
            "summary": f"HN Show · by {it.get('by', '')}",
            "_rank": it.get("score", 0),
        })
    out.sort(key=lambda x: -x["_rank"])
    return out


def fetch_github():
    t = _get("https://github.com/trending").text
    arts = re.findall(r'<article class="Box-row">(.*?)</article>', t, re.S)
    out = []
    for a in arts:
        m = re.search(r'<h2[^>]*>\s*<a[^>]*href="([^"]+)"', a, re.S)
        if not m:
            continue
        repo = m.group(1).strip("/")
        dm = re.search(r'<p[^>]*class="[^"]*col-9[^"]*"[^>]*>(.*?)</p>', a, re.S)
        desc = _clean(dm.group(1)) if dm else ""
        sm = re.search(r'([\d,]+)\s+stars today', a)
        stars = int(sm.group(1).replace(",", "")) if sm else 0
        lm = re.search(r'itemprop="programmingLanguage"[^>]*>\s*([^<]+?)\s*<', a)
        lang = lm.group(1) if lm else ""
        out.append({
            "title": repo,
            "url": "https://github.com/" + repo,
            "heat": f"{stars:,} stars today" if stars else "",
            "summary": " · ".join(x for x in [lang, desc[:160]] if x),
        })
    return out


def _rss_items(xml_text, ns_ok=True):
    """极简 RSS / Atom 解析：返回 [(local_name -> [元素...])] 列表。"""
    root = ET.fromstring(xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text)
    items = []
    for el in root.iter():
        if _local(el.tag) in ("item", "entry"):
            items.append(list(el))
    return items


def fetch_ph():
    r = _get("https://www.producthunt.com/feed")
    items = _rss_items(r.text)
    out = []
    for ch in items:
        d = {}
        for c in ch:
            k = _local(c.tag)
            if k == "link":
                v = c.attrib.get("href") or (c.text or "").strip()
            else:
                v = (c.text or "").strip()
            if k in ("title", "link", "content", "summary", "published", "updated"):
                d.setdefault(k, v)
            if k == "author":
                for sub in c:
                    if _local(sub.tag) == "name":
                        d["author"] = (sub.text or "").strip()
        title = _clean(d.get("title", ""))
        if not title:
            continue
        body = _clean(d.get("content") or d.get("summary") or "")
        body = body.split(" Discussion ")[0].strip()
        out.append({
            "title": title,
            "url": d.get("link", ""),
            "heat": "",
            "summary": " · ".join(x for x in [d.get("author", ""), body[:140]] if x),
        })
    return out[:30]


def fetch_bilibili():
    r = _get("https://api.bilibili.com/x/web-interface/popular?ps=30&pn=1")
    d = r.json()
    out = []
    for v in (d.get("data") or {}).get("list", []):
        stat = v.get("stat") or {}
        view = stat.get("view") or 0
        desc = re.sub(r"\s+", " ", v.get("desc", "") or "").strip()
        try:
            view_s = f"{view / 10000:.1f}万播放"
        except Exception:
            view_s = f"{view} 播放"
        out.append({
            "title": v.get("title", ""),
            "url": f"https://www.bilibili.com/video/{v.get('bvid', '')}",
            "heat": view_s,
            "summary": f"UP主 {v.get('owner', {}).get('name', '')} · 分区 {v.get('tname', '')} · {desc[:80]}",
        })
    return out


def fetch_baidu():
    r = _get("https://top.baidu.com/board?tab=realtime")
    r.encoding = "utf-8"
    m = re.search(r"<!--s-data:(.*?)-->", r.text, re.S)
    if not m:
        raise RuntimeError("没有找到百度的 s-data")
    d = json.loads(m.group(1))
    out = []
    for card in (d.get("data") or {}).get("cards", []):
        for it in (card.get("content") or []):
            word = it.get("word")
            if not word:
                continue
            hot = it.get("hotScore") or ""
            out.append({
                "title": word,
                "url": it.get("url") or it.get("appUrl") or "",
                "heat": f"{hot} 热度" if hot else "",
                "summary": (it.get("desc") or "")[:120],
            })
    return out


def fetch_google_trends():
    r = _get("https://trends.google.com/trending/rss?geo=US")
    root = ET.fromstring(r.text.encode("utf-8"))
    out = []
    for it in root.iter():
        if _local(it.tag) != "item":
            continue
        title = traffic = ""
        news = []
        for c in it:
            k = _local(c.tag)
            if k == "title":
                title = (c.text or "").strip()
            elif k == "approx_traffic":
                traffic = (c.text or "").strip()
            elif k == "news_item_title":
                news.append((c.text or "").strip())
        if not title:
            continue
        out.append({
            "title": title,
            "url": "https://trends.google.com/trending/rss?geo=US",
            "heat": f"{traffic} 搜索" if traffic else "",
            "summary": ("相关新闻：" + "；".join(news[:2]))[:160],
        })
    return out


def fetch_v2ex():
    d = _get("https://www.v2ex.com/api/topics/hot.json").json()
    out = []
    for v in d:
        out.append({
            "title": v.get("title", ""),
            "url": v.get("url", ""),
            "heat": f"{v.get('replies', 0)} 回复",
            "summary": f"节点 {v.get('node', {}).get('title', '')} · {_clean(v.get('content', ''))[:90]}",
        })
    return out


def _fetch_rss(url):
    r = _get(url)
    out = []
    for ch in _rss_items(r.text):
        d = {}
        for c in ch:
            k = _local(c.tag)
            if k == "link":
                v = c.attrib.get("href") or (c.text or "").strip()
            else:
                v = (c.text or "").strip()
            if k in ("title", "link", "description", "summary", "content", "pubDate", "published"):
                d.setdefault(k, v)
        title = _clean(d.get("title", ""))
        if not title:
            continue
        desc = _clean(d.get("description") or d.get("summary") or d.get("content") or "")
        out.append({"title": title, "url": d.get("link", ""), "heat": "", "summary": desc[:160]})
    return out


def fetch_sspai():
    return _fetch_rss("https://sspai.com/feed")


def fetch_ithome():
    return _fetch_rss("https://www.ithome.com/rss/")


def fetch_ifanr():
    return _fetch_rss("https://www.ifanr.com/feed")


def fetch_appstore():
    d = _get("https://rss.applemarketingtools.com/api/v2/us/apps/top-free/25/apps.json").json()
    out = []
    for i, a in enumerate((d.get("feed") or {}).get("results", []), 1):
        genres = a.get("genres") or []
        gnames = [g.get("name", "") for g in genres if isinstance(g, dict)][:2]
        out.append({
            "title": a.get("name", ""),
            "url": a.get("url", ""),
            "heat": f"免费榜第 {i}",
            "summary": " · ".join(x for x in [a.get("artistName", ""), " / ".join(gnames)] if x),
        })
    return out[:20]


def fetch_zhihu():
    """知乎热榜：话题面比科技圈宽，能看到生活、消费、娱乐里的讨论。"""
    d = _get("https://www.zhihu.com/api/v3/feed/topstory/hot-list-web?limit=20&desktop=true").json()
    out = []
    for it in d.get("data", []):
        t = it.get("target") or {}
        title = ((t.get("title_area") or {}).get("text") or t.get("title") or "").strip()
        if not title:
            continue
        out.append({
            "title": title,
            "url": (t.get("link") or {}).get("url") or "",
            "heat": (t.get("metrics_area") or {}).get("text") or "",
            "summary": ((t.get("excerpt_area") or {}).get("text") or "").strip()[:140],
        })
    return out


def fetch_tieba():
    """百度贴吧热议：更草根、更生活化的讨论。"""
    d = _get("https://tieba.baidu.com/hottopic/browse/topicList").json()
    lst = ((d.get("data") or {}).get("bang_topic") or {}).get("topic_list") or []
    out = []
    for it in lst:
        title = str(it.get("topic_name", "")).strip()
        if not title:
            continue
        n = it.get("discuss_num") or 0
        try:
            n = int(n)
        except Exception:
            n = 0
        heat = f"{n / 10000:.0f} 万讨论" if n >= 10000 else (f"{n} 讨论" if n else "")
        out.append({
            "title": title,
            "url": html.unescape(str(it.get("topic_url") or "")),
            "heat": heat,
            "summary": str(it.get("topic_desc") or "").strip()[:140],
        })
    return out


def fetch_smzdm():
    """什么值得买原创榜：消费、生活、户外、吃喝玩乐里的真实需求。"""
    r = _get("https://post.smzdm.com/feed/")
    out = []
    for ch in _rss_items(r.text):
        d = {_local(c.tag): (c.text or "").strip() for c in ch}
        title = _clean(d.get("title", ""))
        if not title:
            continue
        desc = _clean(d.get("description", ""))
        cat = d.get("category", "").strip()
        out.append({
            "title": title,
            "url": d.get("link", ""),
            "heat": "",
            "summary": " · ".join(x for x in [cat, desc[:120]] if x),
        })
    return out


# ------------------------------------------------------------------ 汇总
SOURCES = [
    ("Hacker News", "HN", fetch_hn, 20),
    ("HN Show", "HS", fetch_hn_show, 12),
    ("GitHub Trending", "GH", fetch_github, 12),
    ("Product Hunt", "PH", fetch_ph, 15),
    ("B站热门", "BL", fetch_bilibili, 15),
    ("百度热榜", "BD", fetch_baidu, 15),
    ("Google Trends US", "GT", fetch_google_trends, 10),
    ("V2EX 热门", "VX", fetch_v2ex, 10),
    ("少数派", "SP", fetch_sspai, 8),
    ("IT之家", "IT", fetch_ithome, 8),
    ("爱范儿", "IF", fetch_ifanr, 8),
    ("App Store 免费榜", "AS", fetch_appstore, 10),
    ("知乎热榜", "ZH", fetch_zhihu, 15),
    ("贴吧热议", "TB", fetch_tieba, 12),
    ("什么值得买", "SM", fetch_smzdm, 10),
]


def fetch_all():
    """并发抓所有源。返回 {"sources": {label: {"prefix", "items"}}, "errors": {label: msg}}。"""
    def run(entry):
        label, prefix, fn, limit = entry
        try:
            items = fn()
            return label, {"prefix": prefix, "items": items[:limit]}, None
        except Exception as e:  # 单个源挂了不影响其它源
            return label, {"prefix": prefix, "items": []}, f"{type(e).__name__}: {e}"

    sources, errors = {}, {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        for label, block, err in ex.map(run, SOURCES):
            if block["items"]:
                sources[label] = block
            if err:
                errors[label] = err
    return {"sources": sources, "errors": errors}


def build_digest(payload):
    """把原始信号压成带编号的摘要文本。返回 (digest, index, total)。"""
    lines, index = [], {}
    total = 0
    for label, block in payload["sources"].items():
        prefix = block["prefix"]
        lines.append(f"## {label}")
        for i, it in enumerate(block["items"], 1):
            code = f"{prefix}{i}"
            index[code] = {"source": label, **it}
            total += 1
            heat = f" | 热度: {it['heat']}" if it.get("heat") else ""
            lines.append(f"[{code}] {it['title']}{heat}")
            if it.get("summary"):
                lines.append(f"  {it['summary'][:160]}")
            lines.append(f"  {it.get('url', '')}")
        lines.append("")
    return "\n".join(lines), index, total


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    data = fetch_all()
    digest, index, total = build_digest(data)
    print(f"总信号 {total} 条，来源 {len(data['sources'])} 个，错误：{data['errors']}")
    print(digest[:1500])
