// 今天干啥 · 云端接口 Worker（Cloudflare Workers + KV）
// 静态页面在 GitHub Pages；这个 Worker 只负责两件需要服务端的事：
//   1) 收「行/不行」投票（POST /api/feedback），生成时由 radar.py 读回（GET /api/feedback）
//   2) 云端「换一批」：触发 GitHub Actions 的 daily.yml，并返回运行状态
// 绑定：TODAY_KV（KV 命名空间）、GITHUB_TOKEN（secret_text，只由 GitHub API 使用，不下发浏览器）

const REPO = "falonmottermozu-beep/today-daily";
const WORKFLOW = "daily.yml";
const SITE_ORIGIN = "https://falonmottermozu-beep.github.io";
const ALLOWED_ORIGINS = new Set([
  SITE_ORIGIN,
  "http://127.0.0.1:8765", "http://localhost:8765",
  "https://127.0.0.1:8765", "https://localhost:8765",
]);
const COOLDOWN_MS = 30 * 1000;

function corsHeaders(request) {
  const origin = request.headers.get("Origin") || "";
  return {
    "Access-Control-Allow-Origin": ALLOWED_ORIGINS.has(origin) ? origin : SITE_ORIGIN,
    "Vary": "Origin",
    "Access-Control-Allow-Methods": "GET,POST,OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
    "Access-Control-Max-Age": "86400",
  };
}

function reply(obj, status, request) {
  return new Response(JSON.stringify(obj), {
    status: status || 200,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      ...corsHeaders(request),
    },
  });
}

function originOk(request) {
  const origin = request.headers.get("Origin");
  return !origin || ALLOWED_ORIGINS.has(origin);
}

function sleep(ms) { return new Promise(function (resolve) { setTimeout(resolve, ms); }); }

function dateOk(value) {
  return /^\d{4}-\d{2}-\d{2}$/.test(value || "") && !Number.isNaN(Date.parse(value + "T00:00:00Z"));
}

async function gh(env, path, init) {
  if (!env.GITHUB_TOKEN) throw new Error("GITHUB_TOKEN binding missing");
  const opts = init || {};
  const headers = {
    "Authorization": "Bearer " + env.GITHUB_TOKEN,
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "today-daily-api-worker",
    "Content-Type": "application/json",
  };
  if (opts.headers) Object.assign(headers, opts.headers);
  return fetch("https://api.github.com" + path, { ...opts, headers });
}

async function listVotes(env, date) {
  // 每个浏览器每个点子一个 KV key：v:<date>:<vid>:<encodeURIComponent(name)>
  // 同浏览器改票（行↔不行）会覆盖同一条，不会重复计数。
  const prefix = date ? "v:" + date + ":" : "v:";
  const votes = [];
  let cursor;
  for (let page = 0; page < 20; page++) {
    const listing = await env.TODAY_KV.list({ prefix: prefix, cursor: cursor });
    for (const entry of listing.keys || []) {
      try {
        const raw = await env.TODAY_KV.get(entry.name);
        if (!raw) continue;
        const v = JSON.parse(raw);
        if (v && v.date && v.name && (v.vote === "up" || v.vote === "down")) votes.push(v);
      } catch (err) { /* 坏数据跳过 */ }
    }
    if (listing.list_complete) break;
    cursor = listing.cursor;
  }
  votes.sort(function (a, b) { return String(a.at || "").localeCompare(String(b.at || "")); });
  return votes;
}

async function handleFeedback(request, env, url) {
  if (request.method === "GET") {
    const date = (url.searchParams.get("date") || "").trim();
    if (date && !dateOk(date)) return reply({ ok: false, message: "date 格式不对" }, 400, request);
    const votes = await listVotes(env, date);
    return reply({ ok: true, votes: votes }, 200, request);
  }
  if (!originOk(request)) return reply({ ok: false, message: "来源不允许" }, 403, request);
  let body;
  try { body = await request.json(); } catch (err) { return reply({ ok: false, message: "JSON 格式不对" }, 400, request); }
  const date = String(body.date || "").trim();
  const name = String(body.name || "").trim();
  const kind = String(body.kind || "").trim();
  const vote = String(body.vote || "").trim();
  let vid = String(body.vid || "").trim() || "anon";
  if (!dateOk(date) || !name || name.length > 120 || kind.length > 20 || (vote !== "up" && vote !== "down")) {
    return reply({ ok: false, message: "参数不对" }, 400, request);
  }
  if (!/^[A-Za-z0-9_-]{1,64}$/.test(vid)) vid = "anon";
  const at = new Date().toISOString();
  const key = "v:" + date + ":" + vid + ":" + encodeURIComponent(name.slice(0, 80));
  const record = { date: date, name: name, kind: kind, vote: vote, at: at };
  await env.TODAY_KV.put(key, JSON.stringify(record));
  let count = 0;
  try { count = (await listVotes(env, date)).length; } catch (err) { /* 不影响投票成功 */ }
  return reply({ ok: true, message: "记下了。下次挑点子会参考你的口味。", count: count }, 200, request);
}

async function handleRefresh(request, env) {
  if (!originOk(request)) return reply({ ok: false, message: "来源不允许" }, 403, request);
  let last = null;
  try { const raw = await env.TODAY_KV.get("state:refresh"); if (raw) last = JSON.parse(raw); } catch (err) { last = null; }
  if (last && last.at && Date.now() - last.at < COOLDOWN_MS) {
    const wait = Math.ceil((COOLDOWN_MS - (Date.now() - last.at)) / 1000);
    return reply({ ok: false, message: "刚点过，等 " + wait + " 秒再点一下。", retry_after: wait }, 429, request);
  }
  const started = Date.now();
  let resp;
  try {
    resp = await gh(env, "/repos/" + REPO + "/actions/workflows/" + WORKFLOW + "/dispatches", {
      method: "POST",
      body: JSON.stringify({ ref: "main" }),
    });
  } catch (err) {
    return reply({ ok: false, message: "没连上 GitHub，没法开始换。" }, 502, request);
  }
  if (resp.status !== 204) {
    let detail = "";
    try { detail = (await resp.text()).slice(0, 300); } catch (err) {}
    console.log("dispatch failed", resp.status, detail);
    return reply({ ok: false, message: "GitHub 没接住这次换一批（HTTP " + resp.status + "），稍后再试。" }, 502, request);
  }
  let run = null;
  for (let i = 0; i < 12 && !run; i++) {
    if (i) await sleep(700);
    try {
      const listing = await gh(env, "/repos/" + REPO + "/actions/workflows/" + WORKFLOW + "/runs?event=workflow_dispatch&per_page=5");
      const data = await listing.json();
      for (const item of data.workflow_runs || []) {
        if (Date.parse(item.created_at) >= started - 3000) { run = item; break; }
      }
    } catch (err) { /* 下一轮再查 */ }
  }
  const state = { at: Date.now(), started_at: new Date(started).toISOString(), run_id: run ? run.id : null };
  try { await env.TODAY_KV.put("state:refresh", JSON.stringify(state), { expirationTtl: 86400 }); } catch (err) {}
  return reply({ ok: true, run_id: run ? run.id : null, status: run ? run.status : "queued", message: "正在换，等一会儿…" }, 200, request);
}

async function handleRefreshStatus(request, env, url) {
  let runId = (url.searchParams.get("run_id") || "").trim();
  let state = null;
  try { const raw = await env.TODAY_KV.get("state:refresh"); if (raw) state = JSON.parse(raw); } catch (err) { state = null; }
  if (!runId && state && state.run_id) runId = String(state.run_id);
  if (!runId && state && state.started_at) {
    try {
      const listing = await gh(env, "/repos/" + REPO + "/actions/workflows/" + WORKFLOW + "/runs?event=workflow_dispatch&per_page=5");
      const data = await listing.json();
      for (const item of data.workflow_runs || []) {
        if (Date.parse(item.created_at) >= Date.parse(state.started_at) - 3000) { runId = String(item.id); break; }
      }
    } catch (err) {}
  }
  if (!runId) return reply({ ok: true, status: "unknown", conclusion: null, run_id: null }, 200, request);
  if (!/^\d+$/.test(runId)) return reply({ ok: false, message: "run_id 不对" }, 400, request);
  let resp;
  try { resp = await gh(env, "/repos/" + REPO + "/actions/runs/" + runId); } catch (err) { return reply({ ok: false, message: "查不到这次运行" }, 502, request); }
  const data = await resp.json().catch(function () { return {}; });
  if (!resp.ok) return reply({ ok: false, message: "查不到这次运行（HTTP " + resp.status + "）" }, 502, request);
  return reply({ ok: true, run_id: data.id, status: data.status, conclusion: data.conclusion || null,
    html_url: data.html_url || null, created_at: data.created_at || null, updated_at: data.updated_at || null }, 200, request);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const method = request.method.toUpperCase();
    if (method === "OPTIONS") return new Response(null, { status: 204, headers: corsHeaders(request) });
    if (url.pathname === "/api/health" && method === "GET") {
      return reply({ ok: true, service: "today-daily-cloud", time: new Date().toISOString() }, 200, request);
    }
    if (url.pathname === "/api/feedback" && (method === "GET" || method === "POST")) {
      try { return await handleFeedback(request, env, url); } catch (err) { console.log("feedback error", String(err)); return reply({ ok: false, message: "服务出了点小毛病，稍后再试。" }, 500, request); }
    }
    if (url.pathname === "/api/refresh" && method === "POST") {
      try { return await handleRefresh(request, env); } catch (err) { console.log("refresh error", String(err)); return reply({ ok: false, message: "换一批暂时不可用，稍后再试。" }, 500, request); }
    }
    if (url.pathname === "/api/refresh/status" && method === "GET") {
      try { return await handleRefreshStatus(request, env, url); } catch (err) { console.log("refresh status error", String(err)); return reply({ ok: false, message: "查不到换一批状态" }, 500, request); }
    }
    return reply({ ok: false, message: "not found" }, 404, request);
  },
};
