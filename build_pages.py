#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为《今天干啥》的每一个点子生成独立的静态页（可被搜索引擎收录），
同时写 sitemap.xml / robots.txt。由 radar.rebuild_site_data() 自动调用。

手动重建： python build_pages.py
"""
from __future__ import annotations

import html
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SITE_DIR = ROOT / "site"
IDEAS_DIR = SITE_DIR / "ideas"
SITE_ORIGIN = os.environ.get(
    "SITE_ORIGIN", "https://falonmottermozu-beep.github.io/today-daily"
).rstrip("/")
BILI_URL = os.environ.get("BILI_PROFILE_URL", "https://space.bilibili.com/3747586290748226")

KIND_KEY = {
    "视频": "content",
    "内容选题": "content",
    "小工具": "tool",
    "服务": "service",
    "小生意": "business",
    "资料包": "pack",
    "玩法": "play",
}


def esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def kind_key(kind) -> str:
    return KIND_KEY.get(str(kind or ""), "other")


def idea_file(date: str, no: int) -> str:
    return f"{date}-{no:02d}.html"


def idea_url(date: str, no: int) -> str:
    return f"{SITE_ORIGIN}/ideas/{idea_file(date, no)}"


def iter_ideas(issue: dict):
    main = issue.get("main") or {}
    yield 1, main, True
    for index, pick in enumerate(issue.get("picks") or []):
        yield index + 2, pick or {}, False


def evidence_html(items) -> str:
    items = items or []
    if not items:
        return '<p class="idea-muted">今天没找到能直接对上的单条信号，先当方向灵感，动手前自己再查一下。</p>'
    out = []
    for item in items:
        title = esc(item.get("title"))
        source = esc(item.get("source"))
        url = str(item.get("url") or "")
        heat = str(item.get("heat") or "").strip()
        tail = f'<span class="idea-heat">{esc(heat)}</span>' if heat else ""
        if url.startswith(("http://", "https://")):
            out.append(
                f'<li><a href="{esc(url)}" target="_blank" rel="noopener noreferrer">'
                f"{source} · {title}</a>{tail}</li>"
            )
        else:
            out.append(f"<li>{source} · {title}{tail}</li>")
    return '<ul class="idea-ev">' + "".join(out) + "</ul>"


def _score(item) -> int:
    try:
        return max(0, min(100, int(item.get("score") or 0)))
    except Exception:
        return 0


def blocks_for(issue: dict, item: dict, is_main: bool) -> list[tuple[str, str]]:
    """返回 [(小标题, 已经转义好的 HTML 段落), ...]。"""
    blocks = []
    why = str(item.get("why_now") or "").strip()
    if why:
        blocks.append(("为什么是现在", f"<p>{esc(why)}</p>" + evidence_html(item.get("evidence"))))

    if is_main:
        if item.get("who") or item.get("pain"):
            blocks.append((
                "给谁用，他们卡在哪",
                f'<p><strong class="idea-label">给谁用</strong>{esc(item.get("who"))}</p>'
                f'<p><strong class="idea-label">他们卡在哪</strong>{esc(item.get("pain"))}</p>',
            ))
        if item.get("money") or item.get("market"):
            blocks.append((
                "钱从哪来",
                f'<p><strong class="idea-label">怎么收钱</strong>{esc(item.get("money"))}</p>'
                f'<p><strong class="idea-label">市场多大</strong>{esc(item.get("market"))}</p>',
            ))
        if item.get("product") or item.get("sell"):
            blocks.append((
                "做成啥样",
                f"<p>{esc(item.get('product'))}</p>"
                + (f'<p><strong class="idea-label">一句卖点</strong>{esc(item.get("sell"))}</p>' if item.get("sell") else ""),
            ))
        if item.get("cost") or item.get("time") or item.get("tools"):
            blocks.append((
                "要花多少、多久",
                f'<p><strong class="idea-label">花多少钱</strong>{esc(item.get("cost"))}</p>'
                f'<p><strong class="idea-label">最快多久</strong>{esc(item.get("time"))}</p>'
                f'<p><strong class="idea-label">要谁来做</strong>{esc(item.get("tools"))}</p>',
            ))
        if item.get("first_step") or item.get("risk"):
            blocks.append((
                "第一步，和要小心的事",
                f'<p><strong class="idea-label">第一步先做</strong>{esc(item.get("first_step"))}</p>'
                f'<p><strong class="idea-label">要小心</strong>{esc(item.get("risk"))}</p>',
            ))
        comp = item.get("competitors")
        val = item.get("validate")
    else:
        if item.get("who"):
            blocks.append(("给谁用", f"<p>{esc(item.get('who'))}</p>"))
        if item.get("money"):
            blocks.append(("钱从哪来", f"<p>{esc(item.get('money'))}</p>"))
        if item.get("mvp"):
            blocks.append(("先做成啥样", f"<p>{esc(item.get('mvp'))}</p>"))
        if item.get("effort"):
            blocks.append(("要多久、谁来做", f"<p>{esc(item.get('effort'))}</p>"))
        comp = item.get("competition")
        val = item.get("validate")

    if comp:
        blocks.append(("别人在做没", f"<p>{esc(comp)}</p>"))
    if val:
        blocks.append(("最快怎么验证", f"<p>{esc(val)}</p>"))
    return blocks


COPY_SCRIPT = """<script>
(function () {
  var btn = document.getElementById('copyIdea');
  var src = document.getElementById('ideaBrief');
  if (!btn || !src) return;
  function done(ok) {
    var old = btn.textContent;
    btn.textContent = ok ? '已复制 ✓ 去粘贴给反重力' : '没复制上，手动选中试试';
    btn.classList.toggle('is-copied', !!ok);
    window.setTimeout(function () { btn.textContent = old; btn.classList.remove('is-copied'); }, 2400);
  }
  btn.addEventListener('click', function () {
    var text = (src.textContent || '').trim();
    function fallback() {
      var ta = document.createElement('textarea');
      ta.value = text; ta.setAttribute('readonly', '');
      ta.style.position = 'fixed'; ta.style.left = '-9999px';
      document.body.appendChild(ta); ta.select();
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      document.body.removeChild(ta); done(ok);
    }
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, fallback);
    } else { fallback(); }
  });
})();
</script>"""


def render_idea(issue: dict, no: int, item: dict, is_main: bool) -> str:
    date = str(issue.get("date") or "")
    name = str(item.get("name") or "今天的点子")
    kind = str(item.get("kind") or "")
    what = str(item.get("what") or "")
    brief = str(item.get("brief") or "")
    why = str(item.get("why_now") or "")
    url = idea_url(date, no)
    kk = kind_key(kind)
    score = _score(item)
    reason = str(item.get("score_reason") or "").strip()
    total = 1 + len(issue.get("picks") or [])

    score_html = ""
    if score:
        score_html = (
            f'<p class="idea-score"><span class="idea-score-num">值得做指数 {score}</span>'
            f'<span class="idea-score-reason">{esc(reason)}</span></p>'
        )

    sections = []
    for title, body in blocks_for(issue, item, is_main):
        sections.append(f'<section class="idea-sec"><h2>{esc(title)}</h2>{body}</section>')

    ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": name,
        "description": what,
        "datePublished": date,
        "dateModified": date,
        "inLanguage": "zh-CN",
        "url": url,
        "mainEntityOfPage": url,
        "image": f"{SITE_ORIGIN}/favicon.svg",
        "author": {"@type": "Organization", "name": "今天干啥"},
        "publisher": {"@type": "Organization", "name": "今天干啥"},
        "isPartOf": {"@type": "WebSite", "name": "今天干啥", "url": SITE_ORIGIN + "/"},
        "about": kind,
    }
    ld_text = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")

    return (
        "<!doctype html>\n"
        '<html lang="zh-CN">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{esc(name)} · 今天干啥 · {esc(date)}</title>\n"
        f'<meta name="description" content="{esc(what)}">\n'
        f'<link rel="canonical" href="{esc(url)}">\n'
        '<meta property="og:type" content="article">\n'
        f'<meta property="og:title" content="{esc(name)} · 今天干啥">\n'
        f'<meta property="og:description" content="{esc(what)}">\n'
        f'<meta property="og:url" content="{esc(url)}">\n'
        '<link rel="icon" href="../favicon.svg" type="image/svg+xml">\n'
        '<link rel="stylesheet" href="../idea.css">\n'
        f'<script type="application/ld+json">{ld_text}</script>\n'
        "</head>\n<body>\n"
        '<header class="idea-top">'
        '<a class="idea-brand" href="../index.html"><span class="idea-mark">✳</span>今天干啥</a>'
        '<span class="idea-top-sub">每天两分钟，找点能干的</span>'
        '<a class="idea-home" href="../index.html">看今天这份 →</a>'
        "</header>\n"
        '<main class="idea-wrap">\n'
        f'<nav class="idea-crumb" aria-label="面包屑"><a href="../index.html">今天干啥</a><span aria-hidden="true">/</span><span>{esc(date)} 这一份</span></nav>\n'
        f'<article class="idea-article k-{kk}">\n'
        '<header class="idea-head">\n'
        f'<div class="idea-kicker"><span class="idea-kind k-{kk}">{esc(kind or "点子")}</span>'
        f'<span class="idea-no">IDEA {no:02d}</span><time datetime="{esc(date)}">{esc(date)}</time></div>\n'
        f"<h1>{esc(name)}</h1>\n"
        f'<p class="idea-lead">{esc(what)}</p>\n'
        f"{score_html}\n"
        "</header>\n"
        + "\n".join(sections)
        + "\n"
        '<section class="idea-copy" aria-labelledby="ideaCopyTitle">'
        '<p class="idea-eyebrow">PRONTO · 直接复制</p>'
        '<h2 id="ideaCopyTitle">可以这样跟反重力说</h2>'
        f'<blockquote class="idea-brief" id="ideaBrief">{esc(brief)}</blockquote>'
        '<button class="idea-copy-btn" id="copyIdea" type="button">复制这段话，粘给反重力</button>'
        "</section>\n"
        '<p class="idea-back"><a href="../index.html?date=' + esc(date) + f'">← 回到 {esc(date)} 这一份，看全部 {total} 个点子</a>'
        f' · <a href="{esc(BILI_URL)}" target="_blank" rel="noopener">在 B 站关注「今天干啥」↗</a></p>\n'
        '<p class="idea-disclaimer">上面这些判断是 AI 综合热榜信号给出的看法，热度数字和事实以原始链接为准，没有逐条核实。做之前先点开原帖看一眼。</p>\n'
        "</article>\n</main>\n"
        + COPY_SCRIPT
        + "\n</body>\n</html>\n"
    )


def build_idea_pages(data: dict | None = None) -> int:
    """按 data（{latest, issues}）重建 site/ideas、sitemap.xml、robots.txt。"""
    if data is None:
        data = json.loads((SITE_DIR / "data.json").read_text(encoding="utf-8"))
    issues = data.get("issues") or []
    SITE_DIR.mkdir(exist_ok=True)
    IDEAS_DIR.mkdir(exist_ok=True)
    for old in IDEAS_DIR.glob("*.html"):
        old.unlink()

    count = 0
    urls = [f"{SITE_ORIGIN}/"]
    for issue in issues:
        date = str(issue.get("date") or "")
        if not date:
            continue
        for no, item, is_main in iter_ideas(issue):
            page = render_idea(issue, no, item, is_main)
            (IDEAS_DIR / idea_file(date, no)).write_text(page, encoding="utf-8")
            urls.append(idea_url(date, no))
            count += 1

    latest = str(data.get("latest") or "")
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for i, loc in enumerate(urls):
        lastmod = latest if i > 0 else latest
        lines.append("  <url>")
        lines.append(f"    <loc>{html.escape(loc)}</loc>")
        if lastmod:
            lines.append(f"    <lastmod>{html.escape(lastmod)}</lastmod>")
        lines.append("    <changefreq>daily</changefreq>")
        lines.append(f"    <priority>{'1.0' if i == 0 else '0.7'}</priority>")
        lines.append("  </url>")
    lines.append("</urlset>\n")
    (SITE_DIR / "sitemap.xml").write_text("\n".join(lines), encoding="utf-8")
    (SITE_DIR / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nSitemap: " + SITE_ORIGIN + "/sitemap.xml\n",
        encoding="utf-8",
    )
    print(f"[pages] 生成 {count} 个点子专属页 + sitemap.xml / robots.txt", flush=True)
    return count


if __name__ == "__main__":
    n = build_idea_pages()
    print(f"done: {n} pages")
