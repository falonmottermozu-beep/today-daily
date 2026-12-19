/* 今天干啥 — 把 window.TODAY_DATA 渲染成一期日报 */
(function () {
  "use strict";

  var DATA = window.TODAY_DATA || {};
  var issues = Array.isArray(DATA.issues) ? DATA.issues.slice() : [];
  issues.sort(function (a, b) {
    return String(b && b.date || "").localeCompare(String(a && a.date || ""));
  });

  function $(id) { return document.getElementById(id); }

  var issueRoot = $("issueRoot");
  var headDate = $("headDate");
  var archiveOpen = $("archiveOpen");
  var archiveCount = $("archiveCount");
  var archiveDialog = $("archiveDialog");
  var archiveList = $("archiveList");
  var archiveNote = $("archiveNote");
  var toastEl = $("toast");

  var currentIssue = null;
  var copyTimers = typeof WeakMap === "function" ? new WeakMap() : null;
  var refreshing = false;
  var toastTimer = null;
  var activeKind = null;
  var votes = {};
  var votesHydrated = false;
  var VOTES_KEY = "today-daily-votes";
  var KIND_ORDER = ["视频", "小工具", "服务", "小生意", "资料包", "玩法"];
  var EVENTS_KEY = "today-daily-events";
  var LOCAL_API = (window.location.protocol === "http:" || window.location.protocol === "https:") &&
    (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost" || window.location.hostname === "::1");
  var CLOUD_API_BASE = "https://today-daily-api.today-daily-falon.workers.dev";
  var IS_CLOUD = !LOCAL_API && window.location.protocol === "https:";
  var API_BASE = LOCAL_API ? "" : (IS_CLOUD ? CLOUD_API_BASE : null);
  var VID_KEY = "today-daily-vid";

  function visitorId() {
    try {
      var v = window.localStorage.getItem(VID_KEY);
      if (!v) {
        v = (window.crypto && window.crypto.randomUUID) ? window.crypto.randomUUID()
          : ("v" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10));
        window.localStorage.setItem(VID_KEY, v);
      }
      return v;
    } catch (err) { return "anon"; }
  }

  function trackEvent(type, extra) {
    var ev = { type: String(type || ""), date: currentIssue ? String(currentIssue.date || "") : "", at: new Date().toISOString() };
    if (extra) Object.keys(extra).forEach(function (key) { if (extra[key] != null) ev[key] = extra[key]; });
    try {
      var arr = JSON.parse(window.localStorage.getItem(EVENTS_KEY) || "[]");
      if (!Array.isArray(arr)) arr = [];
      arr.push(ev);
      if (arr.length > 300) arr = arr.slice(arr.length - 300);
      window.localStorage.setItem(EVENTS_KEY, JSON.stringify(arr));
    } catch (err) { /* 存不了也不影响看内容 */ }
    if (LOCAL_API) {
      try {
        fetch("/api/events", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(ev), keepalive: true }).catch(function () {});
      } catch (err2) { /* 只统计，不挡操作 */ }
    }
  }

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function safeUrl(value) {
    var s = String(value || "").trim();
    return /^https?:\/\//i.test(s) ? esc(s) : "#";
  }

  function sourceColor(source) {
    var s = String(source || "");
    if (/product\s*hunt/i.test(s)) return "#D2471F";
    if (/github/i.test(s)) return "#1B1812";
    if (/hacker|hn\b/i.test(s)) return "#F0652F";
    if (/b站|bilibili|哔哩/i.test(s)) return "#00A1D6";
    if (/百度|baidu/i.test(s)) return "#2932E1";
    if (/google/i.test(s)) return "#1A73E8";
    if (/v2ex/i.test(s)) return "#7C705E";
    if (/it之家|ithome/i.test(s)) return "#C01A2A";
    if (/少数派|sspai/i.test(s)) return "#D2471F";
    if (/爱范儿|ifanr/i.test(s)) return "#E2574C";
    if (/app\s*store/i.test(s)) return "#2F7CF6";
    if (/知乎|zhihu/i.test(s)) return "#0066FF";
    if (/贴吧|tieba/i.test(s)) return "#2932E1";
    if (/什么值得买|smzdm/i.test(s)) return "#E2574C";
    return "#D2471F";
  }

  function prettyDate(date) {
    return String(date || "").replace(/-/g, ".");
  }

  function showToast(message) {
    if (!toastEl) return;
    toastEl.textContent = message;
    toastEl.classList.add("show");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(function () {
      toastEl.classList.remove("show");
    }, 2600);
  }

  function voteKey(date, name) {
    return String(date || "") + "||" + String(name || "");
  }

  function saveLocalVotes() {
    try {
      window.localStorage.setItem(VOTES_KEY, JSON.stringify(votes));
    } catch (err) { /* 隐私模式等情况下存不了，不影响看内容 */ }
  }

  function hydrateVotes() {
    if (votesHydrated) return;
    votesHydrated = true;
    try {
      var stored = JSON.parse(window.localStorage.getItem(VOTES_KEY) || "{}");
      if (stored && typeof stored === "object") {
        Object.keys(stored).forEach(function (k) {
          if (stored[k] === "up" || stored[k] === "down") votes[k] = stored[k];
        });
      }
    } catch (err) { /* ignore */ }
    syncVoteUI();
    if (API_BASE == null) return;
    fetch(API_BASE + "/api/feedback", { method: "GET" })
      .then(function (resp) { return resp.ok ? resp.json() : null; })
      .then(function (data) {
        if (!data || !data.ok || !Array.isArray(data.votes)) return;
        data.votes.forEach(function (v) {
          if (v && v.name && (v.vote === "up" || v.vote === "down")) votes[voteKey(v.date, v.name)] = v.vote;
        });
        saveLocalVotes();
        syncVoteUI();
      })
      .catch(function () { /* 静态托管没有 /api/feedback，用本机浏览器的记录就好 */ });
  }

  function syncVoteUI() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-vote-key]"), function (btn) {
      var on = votes[btn.getAttribute("data-vote-key")] === btn.getAttribute("data-vote");
      btn.classList.toggle("is-active", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  function voteRow(issue, item) {
    issue = issue || {};
    item = item || {};
    var date = String(issue.date || "");
    var name = String(item.name || "");
    var kind = String(item.kind || "");
    if (!name) return "";
    var k = voteKey(date, name);
    return (
      '<div class="vote-row">' +
        '<span class="vote-ask">这个点子行吗？</span>' +
        '<button class="vote-btn vote-up" type="button" data-vote="up" data-vote-key="' + esc(k) +
          '" data-vote-date="' + esc(date) + '" data-vote-name="' + esc(name) + '" data-vote-kind="' + esc(kind) +
          '" aria-pressed="false" aria-label="行：' + esc(name) + '">行</button>' +
        '<button class="vote-btn vote-down" type="button" data-vote="down" data-vote-key="' + esc(k) +
          '" data-vote-date="' + esc(date) + '" data-vote-name="' + esc(name) + '" data-vote-kind="' + esc(kind) +
          '" aria-pressed="false" aria-label="不行：' + esc(name) + '">不行</button>' +
      "</div>"
    );
  }

  function submitVote(btn) {
    var date = btn.getAttribute("data-vote-date") || "";
    var name = btn.getAttribute("data-vote-name") || "";
    var kind = btn.getAttribute("data-vote-kind") || "";
    var vote = btn.getAttribute("data-vote") || "";
    if (!date || !name || (vote !== "up" && vote !== "down")) return;
    votes[voteKey(date, name)] = vote;
    saveLocalVotes();
    syncVoteUI();
    trackEvent("vote", { item: name, kind: kind, vote: vote });
    if (API_BASE == null) {
      showToast("已记在这台电脑的浏览器里。");
      return;
    }
    fetch(API_BASE + "/api/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ date: date, name: name, kind: kind, vote: vote, vid: visitorId() })
    })
      .then(function (resp) {
        return resp.json().catch(function () { return {}; }).then(function (data) {
          return { status: resp.status, data: data || {} };
        });
      })
      .then(function (result) {
        if (result.status === 200 && result.data.ok) {
          showToast(result.data.message || "记下了。下次挑点子会参考你的口味。");
        } else {
          showToast("已记在这台电脑的浏览器里。");
        }
      })
      .catch(function () {
        showToast("已记在这台电脑的浏览器里。");
      });
  }

  function issueVolume(issue) {
    var i = issues.indexOf(issue);
    var n = i < 0 ? 1 : issues.length - i;
    return n < 10 ? "0" + n : String(n);
  }

  function kindKey(kind) {
    switch (String(kind || "")) {
      case "小工具": return "tool";
      case "视频": case "内容选题": return "content";
      case "服务": return "service";
      case "小生意": return "business";
      case "资料包": return "pack";
      case "玩法": return "play";
      default: return "other";
    }
  }

  function kindTag(kind) {
    var k = String(kind || "其它").trim() || "其它";
    return '<span class="kind-tag kind-' + kindKey(k) + '">' + esc(k) + "</span>";
  }

  function scoreBadge(score, reason) {
    if (score === null || score === undefined || score === "") return "";
    var n = Number(score);
    if (!isFinite(n)) return "";
    return '<span class="score-badge">值得做指数 <b>' + esc(String(Math.round(n))) + "</b></span>" +
      (reason ? '<span class="score-reason">' + esc(reason) + "</span>" : "");
  }

  function countKinds(items) {
    var counts = {};
    (items || []).forEach(function (item) {
      var label = String((item && item.kind) || "其它").trim() || "其它";
      counts[label] = (counts[label] || 0) + 1;
    });
    return counts;
  }

  // 分类里也要算上主推：不然主推那一类（例如唯一的“小工具”）会从分类栏消失。
  function allIdeaCounts(issue) {
    var picks = Array.isArray(issue.picks) ? issue.picks : [];
    var counts = countKinds(picks);
    var mk = issue.main ? String(issue.main.kind || "").trim() : "";
    if (mk) counts[mk] = (counts[mk] || 0) + 1;
    return counts;
  }

  function orderedKindLabels(counts) {
    var order = KIND_ORDER.filter(function (k) { return counts[k]; });
    Object.keys(counts).forEach(function (k) {
      if (order.indexOf(k) < 0) order.push(k);
    });
    return order;
  }

  function ideaSlug(date, no) {
    return "ideas/" + date + "-" + (no < 10 ? "0" + no : String(no)) + ".html";
  }

  function buildKindStrip(issue) {
    var picks = Array.isArray(issue.picks) ? issue.picks : [];
    if (!picks.length) return "";
    var counts = allIdeaCounts(issue);
    var tags = orderedKindLabels(counts).map(function (label) {
      return '<button class="kind-tag kind-jump kind-' + kindKey(label) + '" type="button" data-kind-jump="' + esc(label) + '">' + esc(label) +
        '<b class="kind-mult">×' + counts[label] + "</b></button>";
    }).join("");
    return '<div class="kind-strip" aria-label="按形式挑点子"><span class="kind-strip-label">按形式逛</span>' + tags + "</div>";
  }

  function buildRefreshButton() {
    return (
      '<button class="refresh-btn" type="button" data-refresh>' +
        '<svg class="refresh-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 6.3"></path><path d="M20 4v7h-7"></path></svg>' +
        '<span class="refresh-label">都不满意？换一批</span>' +
      "</button>"
    );
  }

  function buildPickEvidence(pick) {
    var list = Array.isArray(pick.evidence) ? pick.evidence : [];
    if (!list.length) return "";
    var lis = list.map(function (ev) {
      ev = ev || {};
      var url = safeUrl(ev.url);
      var label = esc(ev.source || "来源") + (ev.title ? " · " + esc(ev.title) : "");
      var heat = ev.heat ? "（" + esc(ev.heat) + "）" : "";
      var inner = url !== "#"
        ? '<a href="' + url + '" target="_blank" rel="noopener noreferrer">' + label + heat + " ↗</a>"
        : label + heat;
      return "<li>" + inner + "</li>";
    }).join("");
    return '<ul class="pick-sources" aria-label="来源">' + lis + "</ul>";
  }

  function pickCardHTML(pick, index) {
    pick = pick || {};
    var no = index + 2;
    var noText = no < 10 ? "0" + no : String(no);
    var codes = Array.isArray(pick.signals) ? pick.signals.join(" · ") : "";
    var scoreLine = scoreBadge(pick.score, pick.score_reason);
    var competition = String(pick.competition || "").trim();
    var validate = String(pick.validate || "").trim();
    return (
      '<article class="pick-card kind-' + kindKey(pick.kind) + '" id="pick-' + noText + '">' +
        '<div class="pick-head">' +
          '<span class="pick-no">IDEA ' + noText + "</span>" +
          kindTag(pick.kind) +
          (codes ? '<span class="pick-codes">' + esc(codes) + "</span>" : "") +
        "</div>" +
        '<h3 class="pick-name">' + esc(pick.name) + "</h3>" +
        '<p class="pick-what">' + esc(pick.what) + "</p>" +
        '<p class="pick-page"><a class="idea-link" data-idea-name="' + esc(pick.name) + '" href="' + esc(ideaSlug(currentIssue.date, no)) + '">有独立页 · 可搜可转 ↗</a></p>' +
        (scoreLine ? '<p class="pick-scoreline">' + scoreLine + "</p>" : "") +
        voteRow(currentIssue, pick) +
        '<div class="pick-why"><span class="pick-label">为什么是现在</span><p>' + esc(pick.why_now) + "</p></div>" +
        '<dl class="pick-facts">' +
          "<div><dt>给谁用</dt><dd>" + esc(pick.who) + "</dd></div>" +
          "<div><dt>钱从哪来</dt><dd>" + esc(pick.money) + "</dd></div>" +
          "<div><dt>要多久、谁来做</dt><dd>" + esc(pick.effort) + "</dd></div>" +
          (competition ? "<div><dt>别人在做没</dt><dd>" + esc(competition) + "</dd></div>" : "") +
          (validate ? "<div><dt>最快怎么验证</dt><dd>" + esc(validate) + "</dd></div>" : "") +
        "</dl>" +
        '<details class="pick-more">' +
          "<summary>看怎么做 · 来源</summary>" +
          '<div class="pick-more-body">' +
            '<p class="pick-label">先做成啥样</p><p class="pick-mvp">' + esc(pick.mvp) + "</p>" +
            '<p class="pick-label">可以这样跟AI说</p><p class="pick-brief">' + esc(pick.brief) + "</p>" +
            buildPickEvidence(pick) +
          "</div>" +
        "</details>" +
        '<button class="pick-copy" type="button" data-copy-pick="' + index + '">' +
          '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>' +
          '<span class="pick-copy-label">复制这段，粘给AI</span>' +
        "</button>" +
      "</article>"
    );
  }

  function buildCatTabs(issue) {
    var picks = Array.isArray(issue.picks) ? issue.picks : [];
    var counts = allIdeaCounts(issue);
    var tabs = orderedKindLabels(counts).map(function (label) {
      return '<button class="cat-tab kind-' + kindKey(label) + '" type="button" role="tab" data-kind-tab="' + esc(label) + '" aria-selected="false">' +
        esc(label) + '<span class="cat-n">' + counts[label] + "</span></button>";
    }).join("");
    return '<div class="cat-tabs" id="catTabs" role="tablist" aria-label="按形式挑点子">' + tabs + "</div>";
  }

  function buildPicks(issue) {
    var picks = Array.isArray(issue.picks) ? issue.picks : [];
    if (!picks.length) return buildBackups(issue);
    return (
      '<section class="chapter picks-section" id="moreIdeas" aria-labelledby="moreTitle">' +
        '<div class="chapter-head">' +
          '<span class="chapter-num">07</span>' +
          '<h2 id="moreTitle">按形式挑 · 还有 ' + picks.length + " 个点子</h2>" +
          '<span class="chapter-en">MORE IDEAS</span>' +
        "</div>" +
        '<p class="picks-lead">不想做上面那个？点一个形式，看看这一类今天还能干啥。每张卡里都有具体做法、来源，和一段能直接粘给AI的话。</p>' +
        buildCatTabs(issue) +
        '<p class="cat-summary" id="catSummary"></p>' +
        '<div class="picks-grid" id="pickGrid"></div>' +
      "</section>"
    );
  }

  function renderPickGrid(kind) {
    if (!currentIssue) return;
    var picks = Array.isArray(currentIssue.picks) ? currentIssue.picks : [];
    if (!picks.length) return;
    var counts = allIdeaCounts(currentIssue);
    var kinds = orderedKindLabels(counts);
    if (!kind || kinds.indexOf(kind) < 0) kind = kinds[0];
    activeKind = kind;
    var grid = $("pickGrid");
    if (!grid) return;
    var html = "";
    picks.forEach(function (pick, index) {
      if (String((pick && pick.kind) || "") === kind) html += pickCardHTML(pick, index);
    });
    if (!html && currentIssue.main && String(currentIssue.main.kind || "") === kind) {
      html = '<div class="picks-empty picks-main-only"><strong>这一类今天最值得做的，就是上面的主推「' +
        esc(currentIssue.main.name) + '」。</strong><br><a href="#top">回顶部看完整拆解 ↑</a></div>';
    }
    grid.innerHTML = html || '<p class="picks-empty">这一类今天暂时没有点子，换个形式看看。</p>';
    Array.prototype.forEach.call(document.querySelectorAll("[data-kind-tab]"), function (tab) {
      var on = tab.getAttribute("data-kind-tab") === kind;
      tab.classList.toggle("is-active", on);
      tab.setAttribute("aria-selected", on ? "true" : "false");
    });
    var summary = $("catSummary");
    if (summary) {
      var mainKind = currentIssue.main ? String(currentIssue.main.kind || "") : "";
      summary.textContent = kind + " · 今天有 " + counts[kind] + " 个点子" +
        (mainKind === kind ? "（今天主推也属于这一类，在最上面）" : "");
    }
  }

  function jumpToKind(kind) {
    activeKind = kind;
    renderPickGrid(kind);
    var sec = $("moreIdeas");
    if (sec) sec.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function buildEvidence(main) {
    var list = Array.isArray(main.evidence) ? main.evidence : [];
    if (!list.length) {
      return '<div class="evidence-empty">今天没找到能直接对上的原始信号。先别急着冲，点开几个热榜再确认一下。</div>';
    }
    var cards = list.map(function (ev) {
      ev = ev || {};
      var url = safeUrl(ev.url);
      var linked = url !== "#";
      var tag = linked ? "a" : "div";
      var attrs = linked
        ? ' href="' + url + '" target="_blank" rel="noopener noreferrer"'
        : "";
      var heat = ev.heat
        ? '<p class="ev-heat">' + esc(ev.heat) + "</p>"
        : "";
      var go = linked ? '<span class="ev-go">去看看原帖 ↗</span>' : "";
      return (
        "<" + tag + ' class="evidence-card"' + attrs + ">" +
          '<div class="ev-top">' +
            '<span class="ev-source"><span class="ev-dot" style="background:' + sourceColor(ev.source) + '"></span>' + esc(ev.source) + "</span>" +
            '<span class="ev-code">' + esc(ev.code) + "</span>" +
          "</div>" +
          '<h3 class="ev-title">' + esc(ev.title) + "</h3>" +
          heat +
          go +
        "</" + tag + ">"
      );
    }).join("");
    return '<div class="evidence-grid">' + cards + "</div>";
  }

  function buildBackups(issue) {
    var list = Array.isArray(issue.backups) ? issue.backups : [];
    if (!list.length) return "";
    var cards = list.map(function (b, i) {
      b = b || {};
      return (
        '<div class="backup-card">' +
          '<span class="backup-no">BACKUP ' + (i + 1 < 10 ? "0" + (i + 1) : i + 1) + "</span>" +
          '<h3 class="backup-name">' + esc(b.name) + "</h3>" +
          '<p class="backup-line">' + esc(b.line) + "</p>" +
        "</div>"
      );
    }).join("");
    return (
      '<section class="chapter" aria-label="两个备选">' +
        '<div class="chapter-head">' +
          '<span class="chapter-num">07</span>' +
          "<h2>还备了两个</h2>" +
          '<span class="chapter-en">BACKUPS</span>' +
        "</div>" +
        '<div class="backup-grid">' + cards + "</div>" +
      "</section>"
    );
  }

  function renderIssue(issue) {
    if (!issue) return;
    currentIssue = issue;
    activeKind = null;

    var main = issue.main || {};
    var stats = issue.stats || {};
    var picks = Array.isArray(issue.picks) ? issue.picks : [];
    var volume = issueVolume(issue);
    var evidenceHtml = buildEvidence(main);
    var moreHtml = buildPicks(issue);
    var totalIdeas = 1 + (picks.length || (Array.isArray(issue.backups) ? issue.backups.length : 0));
    var isLatest = !DATA.latest || issue.date === DATA.latest;
    var kindStripHtml = buildKindStrip(issue);
    var mainScoreHtml = scoreBadge(main.score, main.score_reason);
    var competition = String(main.competitors || "").trim();
    var validate = String(main.validate || "").trim();
    var checkHtml = (competition || validate)
      ? '<div class="check-grid">' +
          (competition ? '<div class="money-card"><p class="mini-label">别人在做没</p><p>' + esc(competition) + "</p></div>" : "") +
          (validate ? '<div class="money-card money-card--accent"><p class="mini-label">最快怎么验证</p><p>' + esc(validate) + "</p></div>" : "") +
        "</div>"
      : "";

    document.title = "今天干啥 · " + (main.name || "今天做啥") +
      (picks.length ? " 等 " + totalIdeas + " 件" : "") + " · " + (issue.date || "");

    if (headDate) {
      headDate.textContent = prettyDate(issue.date) + (issue.weekday ? " · " + issue.weekday : "");
    }
    if (archiveCount) {
      archiveCount.textContent = String(issues.length);
    }

    issueRoot.innerHTML =
      '<article class="issue" data-date="' + esc(issue.date) + '">' +
        '<section class="hero" aria-labelledby="todayLine">' +
          '<div class="dateline">' +
            '<span class="dateline-vol">VOL. ' + volume + "</span>" +
            '<span class="dateline-dot" aria-hidden="true"></span>' +
            "<span>" + esc(issue.date) + " · " + esc(issue.weekday) + "</span>" +
            "<span>每天两分钟，看今天能干啥</span>" +
          "</div>" +
          '<h1 class="today-line" id="todayLine">' + esc(issue.today_line) + "</h1>" +
          '<p class="hero-foot">今天看了 ' + esc(stats.sources) + " 个热榜，翻了 " + esc(stats.total) + " 条信号，挑出 " + totalIdeas + " 个点子" +
            (picks.length ? "：1 个主推 + " + picks.length + " 个别样选择。" : "。") + "</p>" +
          '<div class="hero-actions">' +
            (isLatest
              ? buildRefreshButton() + '<span class="refresh-hint">点一下重新翻热榜，换一批新的（约半分钟）</span>'
              : '<a class="hero-jump" href="./index.html">看今天最新的一份 ↑</a>') +
            (picks.length ? '<a class="hero-jump" href="#moreIdeas">先看别的 ' + picks.length + " 件 ↓</a>" : "") +
          "</div>" +
          kindStripHtml +

          '<div class="main-block">' +
            '<div class="section-kicker"><span class="num">01</span> 今天最推荐 ' + kindTag(main.kind) + ' <span class="en">TOP PICK</span></div>' +
            '<h2 class="main-name' + ((main.name || "").length >= 8 ? " name-long" : "") + '"><span class="name-mark">' + esc(main.name) + "</span></h2>" +
            '<p class="main-what">' + esc(main.what) + "</p>" +
            '<div class="who-line">' +
              '<span class="who-tag">给谁用</span>' +
              '<p class="who-text">' + esc(main.who) + "</p>" +
            "</div>" +
            (mainScoreHtml ? '<div class="score-note">' + mainScoreHtml + "</div>" : "") +
            voteRow(issue, main) +
            '<p class="hero-page"><a class="idea-link" data-idea-name="' + esc(main.name) + '" href="' + esc(ideaSlug(issue.date, 1)) + '">这个点子有独立页 · 可搜可转 ↗</a></p>' +
          "</div>" +
        "</section>" +

        '<section class="chapter" aria-labelledby="whyTitle">' +
          '<div class="chapter-head">' +
            '<span class="chapter-num">02</span>' +
            '<h2 id="whyTitle">为什么现在能火</h2>' +
            '<span class="chapter-en">WHY NOW</span>' +
          "</div>" +
          '<p class="lead-text">' + esc(main.why_now) + "</p>" +
          evidenceHtml +
          checkHtml +
        "</section>" +

        '<section class="chapter" aria-labelledby="moneyTitle">' +
          '<div class="chapter-head">' +
            '<span class="chapter-num">03</span>' +
            '<h2 id="moneyTitle">钱从哪来</h2>' +
            '<span class="chapter-en">WHO PAYS</span>' +
          "</div>" +
          '<div class="money-grid">' +
            '<div class="money-card">' +
              '<p class="mini-label">谁掏钱</p>' +
              "<p>" + esc(main.who) + "</p>" +
            "</div>" +
            '<div class="money-card money-card--accent">' +
              '<p class="mini-label">怎么收钱</p>' +
              "<p>" + esc(main.money) + "</p>" +
            "</div>" +
            '<div class="money-card">' +
              '<p class="mini-label">他们卡在哪</p>' +
              "<p>" + esc(main.pain) + "</p>" +
            "</div>" +
            '<div class="money-card">' +
              '<p class="mini-label">市场多大</p>' +
              "<p>" + esc(main.market) + "</p>" +
            "</div>" +
          "</div>" +
        "</section>" +

        '<section class="chapter" aria-labelledby="productTitle">' +
          '<div class="chapter-head">' +
            '<span class="chapter-num">04</span>' +
            '<h2 id="productTitle">做成啥样</h2>' +
            '<span class="chapter-en">WHAT IT LOOKS LIKE</span>' +
          "</div>" +
          '<p class="product-text">' + esc(main.product) + "</p>" +
          '<div class="sell-ticket">' +
            '<span class="sell-label">一句卖点</span>' +
            '<p class="sell-text">' + esc(main.sell) + "</p>" +
          "</div>" +
        "</section>" +

        '<section class="chapter" aria-labelledby="costTitle">' +
          '<div class="chapter-head">' +
            '<span class="chapter-num">05</span>' +
            '<h2 id="costTitle">要花多少、多久</h2>' +
            '<span class="chapter-en">COST &amp; TIME</span>' +
          "</div>" +
          '<div class="facts-grid">' +
            '<div class="fact">' +
              '<span class="fact-label">花多少钱</span>' +
              "<p>" + esc(main.cost) + "</p>" +
            "</div>" +
            '<div class="fact fact--time">' +
              '<span class="fact-label">最快多久</span>' +
              '<p class="fact-big">' + esc(main.time) + "</p>" +
            "</div>" +
            '<div class="fact">' +
              '<span class="fact-label">要谁来做</span>' +
              "<p>" + esc(main.tools) + "</p>" +
            "</div>" +
          "</div>" +
          '<div class="notes-grid">' +
            '<div class="note">' +
              '<p class="note-title"><span class="note-mark">!</span>要小心</p>' +
              "<p>" + esc(main.risk) + "</p>" +
            "</div>" +
            '<div class="note note--step">' +
              '<p class="note-title"><span class="note-mark">→</span>第一步先做</p>' +
              "<p>" + esc(main.first_step) + "</p>" +
            "</div>" +
          "</div>" +
        "</section>" +

        '<section class="copy-panel" id="copyPanel" aria-labelledby="copyTitle">' +
          '<div class="copy-head">' +
            '<span class="chapter-num">06</span>' +
            '<h2 id="copyTitle">这一段，直接粘给AI</h2>' +
          "</div>" +
          '<p class="copy-lead">下面是一整段现成的话。点一下复制，打开 AI 的对话框，粘贴、发送就行。</p>' +
          '<blockquote class="brief-quote" id="briefText">' + esc(main.brief) + "</blockquote>" +
          '<button class="copy-btn" id="copyBrief" type="button" aria-describedby="copyTip">' +
            '<svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>' +
            '<span class="copy-btn-label">复制这段话，粘给AI</span>' +
          "</button>" +
          '<p class="copy-tip" id="copyTip">也可以手动选中文案复制。公司做完，你只管验收、发布。</p>' +
        "</section>" +

        moreHtml +

        '<p class="disclaimer">' +
          "今天看了 " + esc(stats.sources) + " 个地方的热榜，一共 " + esc(stats.total) + " 条信号。" +
          "上面这些判断是 AI 综合信号给出的看法，热度数字和事实以原始链接为准，没有逐条核实。做之前先自己点开来源看一眼。" +
        "</p>" +
      "</article>";

    var copyBtn = $("copyBrief");
    if (copyBtn) copyBtn.addEventListener("click", copyBrief);
    renderPickGrid(null);

    renderArchiveList();
    if (archiveCount) archiveCount.textContent = String(issues.length);
  }

  function renderArchiveList() {
    if (!archiveList) return;
    archiveList.innerHTML = issues.map(function (item) {
      var m = item.main || {};
      var isCurrent = !!(currentIssue && item.date === currentIssue.date);
      return (
        '<button class="archive-item' + (isCurrent ? " is-current" : "") + '" type="button" data-date="' + esc(item.date) + '"' +
          (isCurrent ? ' aria-current="true"' : "") + ">" +
          '<span class="archive-date">' + esc(prettyDate(item.date)) + "</span>" +
          '<span class="archive-body">' +
            '<span class="archive-name">' + esc(m.name) +
              (item.date === DATA.latest ? '<span class="archive-now">最新</span>' : "") +
            "</span>" +
            '<span class="archive-line">' + esc(item.today_line) + "</span>" +
          "</span>" +
        "</button>"
      );
    }).join("");

    if (archiveNote) {
      archiveNote.textContent = issues.length > 1
        ? "一共 " + issues.length + " 期。点哪期，就看哪期。"
        : "每天一份，攒下来的都在这儿。";
    }
  }

  function openArchive() {
    if (!issues.length || !archiveDialog) return;
    renderArchiveList();
    if (typeof archiveDialog.showModal === "function") archiveDialog.showModal();
    else archiveDialog.setAttribute("open", "");
  }

  function syncUrl(date) {
    try {
      var url = new URL(window.location.href);
      if (!date || date === DATA.latest) url.searchParams.delete("date");
      else url.searchParams.set("date", date);
      window.history.replaceState(null, "", url.toString());
    } catch (err) {
      /* file:// 下个别浏览器不让改地址，看内容不受影响 */
    }
  }

  function legacyCopy(text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.top = "-2000px";
    ta.style.left = "-2000px";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    var ok = false;
    try {
      ta.focus({ preventScroll: true });
      ta.select();
      ta.setSelectionRange(0, text.length);
      ok = document.execCommand("copy");
    } catch (err) {
      ok = false;
    }
    document.body.removeChild(ta);
    return ok;
  }

  function feedbackCopy(btn, label, defaultLabel, ok, item) {
    if (ok) showToast("已复制。打开你常用的 AI 对话框，粘贴发送就行。");
    else showToast("没复制上。上面的字可以手动选中复制。");
    if (!btn || !label || !ok) return;
    trackEvent("copy", { item: item || "" });
    btn.classList.add("is-copied");
    label.textContent = "已复制 ✓ 去粘贴给AI";
    if (copyTimers) {
      var old = copyTimers.get(btn);
      if (old) window.clearTimeout(old);
      copyTimers.set(btn, window.setTimeout(function () {
        btn.classList.remove("is-copied");
        label.textContent = defaultLabel;
        copyTimers.delete(btn);
      }, 2400));
    }
  }

  function copyTextWithFeedback(text, btn, label, defaultLabel, item) {
    if (!text) return;
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () {
        feedbackCopy(btn, label, defaultLabel, true, item);
      }).catch(function () {
        feedbackCopy(btn, label, defaultLabel, legacyCopy(text), item);
      });
    } else {
      feedbackCopy(btn, label, defaultLabel, legacyCopy(text), item);
    }
  }

  function copyBrief() {
    var text = currentIssue && currentIssue.main ? String(currentIssue.main.brief || "") : "";
    var btn = $("copyBrief");
    var label = btn ? btn.querySelector(".copy-btn-label") : null;
    copyTextWithFeedback(text, btn, label, "复制这段话，粘给AI", currentIssue && currentIssue.main ? currentIssue.main.name : "");
  }

  function setRefreshBusy(busy) {
    refreshing = busy;
    Array.prototype.forEach.call(document.querySelectorAll("[data-refresh]"), function (btn) {
      btn.disabled = busy;
      btn.classList.toggle("is-loading", busy);
      var label = btn.querySelector(".refresh-label");
      if (!label) return;
      if (!label.getAttribute("data-idle")) label.setAttribute("data-idle", label.textContent);
      label.textContent = busy ? "正在重新翻热榜…（大约半分钟）" : label.getAttribute("data-idle");
    });
  }

  function reloadFresh() {
    var force = (typeof window.fetch === "function")
      ? window.fetch("data.js", { cache: "reload" })
      : Promise.resolve();
    force.catch(function () { /* 下一个 reload 自己会试 */ }).then(function () {
      window.location.reload();
    });
  }

  function pollCloudRefresh(runId, attempt) {
    fetch(CLOUD_API_BASE + "/api/refresh/status?run_id=" + encodeURIComponent(runId || ""))
      .then(function (resp) {
        return resp.json().catch(function () { return {}; }).then(function (data) {
          return { status: resp.status, data: data || {} };
        });
      })
      .then(function (result) {
        var data = result.data || {};
        if (result.status === 200 && data.ok) {
          if (data.status === "completed") {
            if (data.conclusion === "success") {
              try { window.sessionStorage.setItem("today-refreshed", "1"); } catch (err) {}
              setRefreshBusy(false);
              reloadFresh();
              return;
            }
            setRefreshBusy(false);
            showToast("这次没换成，等一会儿再点一下试试。");
            return;
          }
          if (attempt < 120) {
            window.setTimeout(function () { pollCloudRefresh(data.run_id || runId, attempt + 1); }, 3000);
            return;
          }
        }
        if (attempt < 120) {
          window.setTimeout(function () { pollCloudRefresh(runId, attempt + 1); }, 3000);
          return;
        }
        setRefreshBusy(false);
        showToast("查不到换一批的进度，等会儿刷新看看。");
      })
      .catch(function () {
        if (attempt < 120) {
          window.setTimeout(function () { pollCloudRefresh(runId, attempt + 1); }, 3000);
          return;
        }
        setRefreshBusy(false);
        showToast("连不上换一批的进度，等会儿刷新看看。");
      });
  }

  function doRefresh() {
    if (refreshing) return;
    if (window.location.protocol !== "http:" && window.location.protocol !== "https:") {
      showToast("换一批要用桌面快捷方式打开，本地服务跑起来才行。");
      return;
    }
    setRefreshBusy(true);
    if (!IS_CLOUD) {
      fetch("/api/refresh", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
        .then(function (resp) {
          return resp.json().catch(function () { return {}; }).then(function (data) {
            return { status: resp.status, data: data };
          });
        })
        .then(function (result) {
          var data = result.data || {};
          if (result.status === 200 && data.ok) {
            trackEvent("refresh", {});
            try { window.sessionStorage.setItem("today-refreshed", "1"); } catch (err) {}
            window.location.reload();
            return;
          }
          if (result.status === 409) showToast("正在换，稍等一会儿就好。");
          else showToast(data.message || "这次没换成，稍后再点一下试试。");
          setRefreshBusy(false);
        })
        .catch(function () {
          showToast("连不上本地服务，没换成。请用桌面快捷方式重新打开。");
          setRefreshBusy(false);
        });
      return;
    }
    fetch(CLOUD_API_BASE + "/api/refresh", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
      .then(function (resp) {
        return resp.json().catch(function () { return {}; }).then(function (data) {
          return { status: resp.status, data: data || {} };
        });
      })
      .then(function (result) {
        var data = result.data || {};
        if (result.status === 200 && data.ok) {
          trackEvent("refresh", {});
          pollCloudRefresh(data.run_id || "", 0);
          return;
        }
        if (result.status === 409) showToast("正在换，稍等一会儿就好。");
        else showToast(data.message || "这次没换成，稍后再点一下试试。");
        setRefreshBusy(false);
      })
      .catch(function () {
        showToast("连不上云端的换一批服务，稍后再试。");
        setRefreshBusy(false);
      });
  }

  function bindEvents() {
    if (archiveOpen) archiveOpen.addEventListener("click", openArchive);

    if (issueRoot) {
      issueRoot.addEventListener("click", function (e) {
        var target = e.target;
        if (!(target instanceof Element)) return;
        if (target.closest("[data-refresh]")) {
          doRefresh();
          return;
        }
        var voteBtn = target.closest("[data-vote]");
        if (voteBtn) {
          submitVote(voteBtn);
          return;
        }
        var jump = target.closest("[data-kind-jump]");
        if (jump) {
          jumpToKind(jump.getAttribute("data-kind-jump"));
          return;
        }
        var tab = target.closest("[data-kind-tab]");
        if (tab) {
          renderPickGrid(tab.getAttribute("data-kind-tab"));
          return;
        }
        var pickBtn = target.closest("[data-copy-pick]");
        if (pickBtn) {
          var idx = parseInt(pickBtn.getAttribute("data-copy-pick"), 10);
          var list = currentIssue && Array.isArray(currentIssue.picks) ? currentIssue.picks : [];
          var pick = list[idx];
          if (!pick) return;
          copyTextWithFeedback(String(pick.brief || ""), pickBtn, pickBtn.querySelector(".pick-copy-label"), "复制这段，粘给AI", pick.name || "");
        }
      });
    }

    document.addEventListener("click", function (e) {
      var target = e.target;
      if (!(target instanceof Element)) return;
      var ideaLink = target.closest("a.idea-link");
      if (ideaLink) trackEvent("idea_click", { item: ideaLink.getAttribute("data-idea-name") || "" });
    });

    if (archiveList) {
      archiveList.addEventListener("click", function (e) {
        var target = e.target;
        if (!(target instanceof Element)) return;
        var btn = target.closest("[data-date]");
        if (!btn) return;
        var date = btn.getAttribute("data-date");
        var found = null;
        issues.forEach(function (item) { if (item.date === date) found = item; });
        if (!found) return;
        if (archiveDialog) archiveDialog.close();
        renderIssue(found);
        trackEvent("view", {});
        syncUrl(found.date);
        window.scrollTo(0, 0);
      });
    }

    if (archiveDialog) {
      archiveDialog.addEventListener("click", function (e) {
        if (e.target === archiveDialog) archiveDialog.close();
      });
    }

    Array.prototype.forEach.call(document.querySelectorAll("[data-close]"), function (btn) {
      btn.addEventListener("click", function () {
        var dlg = btn.closest("dialog");
        if (dlg) dlg.close();
      });
    });
  }

  function init() {
    if (!issueRoot) return;
    bindEvents();

    if (!issues.length) {
      document.title = "今天干啥";
      if (archiveOpen) archiveOpen.hidden = true;
      if (archiveCount) archiveCount.textContent = "0";
      issueRoot.innerHTML = '<div class="empty-state">今天的《今天干啥》还没出来。<br>晚点再来翻翻。</div>';
      return;
    }

    var wanted = null;
    try { wanted = new URLSearchParams(window.location.search).get("date"); } catch (err) { wanted = null; }

    var initial = null;
    if (wanted) {
      issues.forEach(function (item) { if (item.date === wanted) initial = item; });
    }
    if (!initial) initial = issues[0];

    renderIssue(initial);
    syncUrl(initial.date);
    hydrateVotes();
    trackEvent("view", {});

    try {
      if (window.sessionStorage.getItem("today-refreshed")) {
        window.sessionStorage.removeItem("today-refreshed");
        showToast("换好了，今天给你换了一批新点子。");
      }
    } catch (err) {
      /* file:// 下个别浏览器不给用 sessionStorage，不影响看内容 */
    }
  }

  init();
})();
