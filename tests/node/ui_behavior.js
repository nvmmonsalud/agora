#!/usr/bin/env node
// M1.2 behavioral harness: EXECUTES the real shipped inline UI script inside
// Node's vm with a stubbed DOM, virtual timers and a scripted fake API.
// Source assertions cannot prove dispatch behavior; this runs the actual JS.
//
// Usage: node ui_behavior.js <path-to-extracted-script.js> [scenario-name]
// Prints one JSON line: {"scenarios":[{name,passed,failures,evidence}]}
"use strict";

const fs = require("fs");
const vm = require("vm");

const scriptPath = process.argv[2];
if (!scriptPath) {
  console.error("usage: node ui_behavior.js <script.js> [scenario]");
  process.exit(2);
}
const only = process.argv[3] || null;
const js = fs.readFileSync(scriptPath, "utf8");

// ---------------------------------------------------------------- fake world
const CAP = "test-capability-token-123";
const SID = "bg123abc";
const DEFAULT_Q = "Should AGI be regulated by a global body, and if so, how?";

const TEMPLATES = [{
  id: "research", name: "Research", emoji: "R",
  description: "Deep research council",
  members: [{ id: "scholar", name: "Scholar", emoji: "S", role: "Long context" }],
}];

const COMPLETED = {
  id: SID, question: DEFAULT_Q, intent: "(template: research)",
  route: ["scholar", "arbiter"], created_at: 1728000000,
  elapsed_total: 12.5, total_tokens: 340,
  agreement_before: 40, agreement_after: 75, fault_line: "global vs national",
  status: "completed",
  responses: [
    { member_id: "scholar", member_name: "Scholar", round: 1,
      text: "Regulate through a global body with real enforcement.",
      elapsed: 3.2, tokens: 120, reasoning_tokens: 10,
      status: "completed", answer_kind: "visible" },
    { member_id: "arbiter", member_name: "Arbiter", round: 1,
      text: "Synthesis: global regulation is viable with safeguards.",
      elapsed: 4.0, tokens: 140, reasoning_tokens: 12,
      status: "completed", answer_kind: "visible" },
  ],
};

const PARTIAL = Object.assign({}, COMPLETED, {
  status: "partial", total_tokens: 120, elapsed_total: 3.2,
  responses: [
    COMPLETED.responses[0],
    { member_id: "arbiter", member_name: "Arbiter", round: 1, text: "",
      elapsed: 0, tokens: 0, reasoning_tokens: 0,
      status: "failed", answer_kind: "no_visible_answer",
      error_code: "provider_unreachable" },
  ],
});

const FAILED = {
  id: SID, question: DEFAULT_Q, intent: null, route: [],
  created_at: 1728000000, elapsed_total: null, total_tokens: null,
  agreement_before: null, agreement_after: null, fault_line: null,
  status: "failed", error_code: "provider_unreachable", responses: [],
};

function headerGet(h, name) {
  if (!h) return null;
  if (typeof h.get === "function") return h.get(name);
  for (const k of Object.keys(h)) {
    if (k.toLowerCase() === name.toLowerCase()) return h[k];
  }
  return null;
}

function makeResponse(status, jsonBody, sseText) {
  const res = {
    status,
    ok: status >= 200 && status < 300,
    json: async () => {
      if (jsonBody === undefined) throw new Error("no json body");
      return jsonBody;
    },
    clone() { return res; },
  };
  if (sseText != null) {
    const bytes = new TextEncoder().encode(sseText);
    res.body = {
      getReader() {
        let sent = false;
        return {
          read: async () => {
            if (sent) return { done: true, value: undefined };
            sent = true;
            return { done: false, value: bytes };
          },
        };
      },
    };
  }
  return res;
}

function apiRouter(cfg) {
  return function route(p, method, requests) {
    if (p === "/api/local-capability") return makeResponse(200, { token: CAP });
    if (p === "/api/templates") return makeResponse(200, { templates: TEMPLATES });
    if (p === "/api/quota") return makeResponse(200, { total_calls: 3, total_tokens: 42 });
    if (p === "/api/council/async" && method === "POST") {
      return makeResponse(cfg.queueStatus || 200,
        cfg.queueBody || { session_id: SID, status: "queued", poll_url: "/api/council/async/" + SID });
    }
    if (p.startsWith("/api/council/async/")) {
      if (cfg.pollStatus) return makeResponse(cfg.pollStatus, cfg.pollBody || { error: "poll boom" });
      const seq = cfg.pollSeq || [{ status: "completed", total_tokens: 340, elapsed: 12.5 }];
      const hits = requests.filter(r => r.path.startsWith("/api/council/async/")).length - 1;
      const item = seq[Math.min(hits, seq.length - 1)];
      return makeResponse(200, Object.assign(
        { session_id: p.split("/").pop() },
        typeof item === "function" ? item() : item));
    }
    if (p.startsWith("/api/sessions/") && p.endsWith("/votes")) {
      return makeResponse(200, { n_voters: 0 });
    }
    if (p.startsWith("/api/sessions/")) {
      const sid = p.split("/")[3];
      const s = typeof cfg.session === "function" ? cfg.session() : (cfg.session || COMPLETED);
      return makeResponse(200, Object.assign({}, s, { id: s.id || sid }));
    }
    if (p === "/api/council" || p === "/api/council/from-template") {
      if (cfg.fgStatus) return makeResponse(cfg.fgStatus, cfg.fgBody || { error: "boom" });
      return makeResponse(200, null, cfg.fgSse || "");
    }
    return makeResponse(404, { error: "unmocked " + method + " " + p });
  };
}

function sse(events) {
  return events.map(e => "data: " + JSON.stringify(e) + "\n\n").join("");
}

function fgBase(sid) {
  return [
    { type: "session", session_id: sid },
    { type: "classify", intent: "test intent", route: ["scholar", "arbiter"],
      members: {
        scholar: { name: "Scholar", role: "Long context" },
        arbiter: { name: "Arbiter", role: "Final word" },
      } },
    { type: "start", member: "scholar", round: 1 },
    { type: "delta", member: "scholar", text: "Regulate globally." },
    { type: "done", member: "scholar", round: 1, elapsed: 1.5, tokens: 40 },
  ];
}

function makeElement(tag) {
  const el = {
    tagName: String(tag || "div").toUpperCase(),
    children: [],
    _handlers: {},
    className: "",
    id: "",
    value: "",
    checked: false,
    disabled: false,
    _text: "",
    _innerHTML: "",
    href: "",
    src: "",
    dataset: {},
    style: {},
    classList: {
      _s: new Set(),
      add() { for (const x of arguments) this._s.add(x); },
      remove() { for (const x of arguments) this._s.delete(x); },
      toggle(x, force) {
        const on = force !== undefined ? !!force : !this._s.has(x);
        if (on) this._s.add(x); else this._s.delete(x);
        return on;
      },
      contains(x) { return this._s.has(x); },
    },
    setAttribute(k, v) { this["attr:" + k] = v; },
    getAttribute(k) { return this["attr:" + k]; },
    appendChild(c) { this.children.push(c); return c; },
    addEventListener(type, fn) {
      (this._handlers[type] = this._handlers[type] || []).push(fn);
    },
    removeEventListener() {},
    querySelector() { return makeElement("div"); },
    querySelectorAll() { return []; },
    scrollIntoView() {},
    focus() {},
    click() { if (typeof this.onclick === "function") return this.onclick(); },
  };
  Object.defineProperty(el, "textContent", {
    get() { return this._text; },
    set(v) {
      const s = v == null ? "" : String(v);
      this._text = s;
      // A real browser reflects textContent into innerHTML (escaped).
      this._innerHTML = s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    },
  });
  Object.defineProperty(el, "innerHTML", {
    get() { return this._innerHTML; },
    set(v) {
      const s = String(v);
      this._innerHTML = s;
      this._text = s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    },
  });
  return el;
}

function makeFetch(state, routeFn) {
  return async function fetch(path, opts) {
    opts = opts || {};
    const method = String(opts.method || "GET").toUpperCase();
    let body = null;
    if (opts.body != null) {
      try { body = JSON.parse(opts.body); } catch (e) { body = opts.body; }
    }
    const rec = {
      path: String(path), method, body,
      capability: headerGet(opts.headers, "X-Agora-Capability"),
      bootstrap: headerGet(opts.headers, "X-Agora-Bootstrap"),
    };
    state.requests.push(rec);
    return routeFn(rec.path, method, state.requests);
  };
}

function makeSandbox(cfg) {
  cfg = cfg || {};
  const timers = [];
  let timerSeq = 0;
  const state = { requests: [] };
  const calls = { markedParse: [], sanitize: [], history: [] };
  const byId = new Map();
  const document = {
    getElementById(id) {
      if (!byId.has(id)) byId.set(id, makeElement("div"));
      return byId.get(id);
    },
    createElement(tag) { return makeElement(tag); },
    querySelector() { return makeElement("div"); },
    querySelectorAll() { return []; },
    addEventListener() {},
    removeEventListener() {},
  };
  document.getElementById("q").value = cfg.question || DEFAULT_Q;
  document.getElementById("budget").value = "0";
  document.getElementById("bgRun").checked = !!cfg.background;
  document.getElementById("forceAll").checked = !!cfg.forceAll;
  document.getElementById("skipR2").checked = !!cfg.skipR2;
  document.getElementById("skipVote").checked = !!cfg.skipVote;
  document.getElementById("source-files").files = [];
  document.getElementById("pdf-source-file").files = [];
  if (cfg.template) document.getElementById("template").value = cfg.template;

  const location = { origin: "http://127.0.0.1:8765", search: cfg.search || "" };
  const sandbox = {
    console: { log() {}, warn() {}, error() {} },
    URL, URLSearchParams, Headers, TextDecoder, TextEncoder, AbortController,
    performance: { now: () => Date.now() },
    location,
    history: {
      replaceState(_s, _t, url) { calls.history.push(url); location.search = url; },
    },
    document,
    setTimeout(fn, ms) { const id = ++timerSeq; timers.push({ id, fn, ms: ms || 0 }); return id; },
    clearTimeout(id) {
      const i = timers.findIndex(t => t.id === id);
      if (i >= 0) timers.splice(i, 1);
    },
    setInterval() { return 0; },
    clearInterval() {},
    fetch: makeFetch(state, cfg.route || apiRouter({})),
    marked: {
      setOptions() {},
      parse(md) { const s = String(md); calls.markedParse.push(s); return s; },
    },
    DOMPurify: {
      addHook() {},
      sanitize(s) { const str = String(s); calls.sanitize.push(str); return str; },
    },
    hljs: {
      getLanguage() { return null; },
      highlightAuto() { return { value: "" }; },
      highlight() { return { value: "" }; },
    },
  };
  sandbox.window = sandbox;
  const context = vm.createContext(sandbox);
  return { context, sandbox, document, state, calls, timers, location };
}

// ------------------------------------------------------------ drive helpers
async function drive(ctx, promise) {
  const timers = ctx.timers;
  const state = { settled: false, value: undefined, error: null };
  promise.then(
    v => { state.settled = true; state.value = v; },
    e => { state.settled = true; state.error = e; });
  let rounds = 0;
  while (!state.settled && rounds < 200) {
    await new Promise(r => setImmediate(r));
    rounds += 1;
    if (!state.settled && timers.length) {
      const t = timers.shift();
      try { t.fn(); } catch (e) { state.settled = true; state.error = e; }
    }
  }
  if (!state.settled) throw new Error("journey did not settle (infinite polling?)");
  if (state.error) throw state.error;
  return state.value;
}

async function assertNoLingeringPolling(ctx, fail, maxExtraTicks) {
  maxExtraTicks = maxExtraTicks || 6;
  const countPoll = () =>
    ctx.state.requests.filter(r => r.path.startsWith("/api/council/async/")).length;
  const before = countPoll();
  for (let i = 0; i < maxExtraTicks; i++) {
    await new Promise(r => setImmediate(r));
    if (ctx.timers.length) {
      const t = ctx.timers.shift();
      try { t.fn(); } catch (e) { /* late timer churn is itself the failure */ }
    }
    await new Promise(r => setImmediate(r));
  }
  const after = countPoll();
  fail.unless(after === before,
    "polling continued after a terminal state: " + before + " -> " + after);
}

function evidenceOf(ctx) {
  const g = id => ctx.document.getElementById(id);
  return {
    phase: g("phase").textContent,
    phaseLog: (ctx.sandbox._phaseLog || []).slice(),
    locationSearch: ctx.location.search,
    historyCalls: ctx.calls.history.slice(),
    footprint: g("footprint").textContent,
    goDisabled: g("go").disabled,
    footerDisplay: g("footer").style.display,
    sessionLink: g("session-link").href,
    exportLink: g("export-link").href,
    pollCount: ctx.state.requests.filter(r => r.path.startsWith("/api/council/async/")).length,
    posts: ctx.state.requests.filter(r => r.method === "POST").map(r => ({
      path: r.path, body: r.body, capability: r.capability })),
    scholarStatus: g("status-scholar").textContent,
    scholarBody: g("body-scholar").innerHTML,
    arbiterStatus: g("status-arbiter").textContent,
    arbiterBody: g("body-arbiter").innerHTML,
    markedParse: ctx.calls.markedParse.slice(),
  };
}

// ----------------------------------------------------------------- scenarios
const SCENARIOS = [
  {
    name: "bg_legacy_ledger_unknown",
    cfg: () => ({background: true, route: apiRouter({session: Object.assign({}, COMPLETED, {
      usage: {calls: 0, total_tokens: 0, estimated_calls: 0, unknown_calls: 0},
    })})}),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      const fp = String(ctx.document.getElementById("footprint").textContent);
      fail.unless(fp.includes("calls unavailable"), "legacy call uncertainty hidden: " + fp);
      fail.unless(!fp.includes("0 calls"), "legacy accounting presented as observed zero: " + fp);
    },
  },
  {
    name: "bg_ledger_footprint",
    cfg: () => ({background: true, route: apiRouter({session: Object.assign({}, COMPLETED, {
      usage: {calls: 9, total_tokens: 340, estimated_calls: 1, unknown_calls: 2},
    })})}),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      const fp = String(ctx.document.getElementById("footprint").textContent);
      fail.unless(fp.includes("9 calls"), "footprint uses response count instead of ledger: " + fp);
      fail.unless(fp.includes("1 estimated") && fp.includes("2 unknown"), "usage uncertainty hidden: " + fp);
    },
  },
  {
    name: "fg_queue_full_restores_controls",
    cfg: () => ({background: false, route: apiRouter({
      fgStatus: 429, fgBody: {error: "Council queue is full", error_code: "queue_full"},
    })}),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      fail.unless(ctx.document.getElementById("phase").textContent === "request rejected", "queue rejection phase missing");
      fail.unless(ctx.document.getElementById("go").disabled === false, "controls stuck after queue rejection");
      fail.unless(String(ctx.document.getElementById("footprint").textContent).includes("queue is full"), "queue error hidden");
    },
  },
  {
    name: "fg_deadline_preserves_partial",
    cfg: () => ({background: false, route: apiRouter({fgSse: sse(fgBase(SID).concat([
      {type: "session_end", session_id: SID, status: "partial", error_code: "deadline_exceeded",
       total_tokens: 17, elapsed: 5, metric_status: "unavailable"},
    ]))})}),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      fail.unless(ctx.document.getElementById("phase").textContent === "partial", "deadline shown as success");
      fail.unless(String(ctx.document.getElementById("footprint").textContent).includes("deadline_exceeded"), "deadline hidden");
      fail.unless(String(ctx.document.getElementById("body-scholar").innerHTML).includes("Regulate globally."), "partial answer lost");
      fail.unless(ctx.document.getElementById("go").disabled === false, "controls stuck after deadline");
    },
  },
  {
    name: "stale_foreground_quota",
    cfg: () => ({background: false, route: apiRouter({
      fgSse: sse(fgBase("oldA").concat([{type: "session_end", session_id: "oldA", status: "completed", total_tokens: 40, elapsed: 1.5, metric_status: "not_requested"}])),
      queueBody: {session_id: "newB", status: "queued"},
      pollSeq: [{status: "partial"}], session: Object.assign({}, PARTIAL, {id: "newB"}),
    })}),
    async run(ctx, fail) {
      const base = ctx.sandbox.fetch;
      let release;
      ctx.sandbox.fetch = (path, opts) => path === "/api/quota"
        ? new Promise(resolve => {release = () => resolve(makeResponse(200, {total_calls: 99, total_tokens: 999}));})
        : base(path, opts);
      const old = ctx.document.getElementById("go").onclick();
      await new Promise(r => setImmediate(r));
      fail.unless(typeof release === "function", "foreground quota not suspended");
      fail.unless(!ctx.document.getElementById("go").disabled, "terminal foreground controls not restored");
      ctx.document.getElementById("bgRun").checked = true;
      await drive(ctx, ctx.document.getElementById("go").onclick());
      const footprint = ctx.document.getElementById("footprint").textContent;
      release();
      await drive(ctx, old);
      fail.unless(ctx.document.getElementById("footprint").textContent === footprint, "old quota overwrote newer run footprint");
      fail.unless(ctx.location.search === "?session=newB", "new run URL lost");
    },
  },
  // Review regressions execute shipped code, with deferred older snapshots.
  ...["poll", "session", "votes"].map(stage => ({
    name: "stale_observer_" + stage,
    cfg: () => ({route: apiRouter({session: Object.assign({}, PARTIAL, {id: "newB"})})}),
    async run(ctx, fail) {
      const base = ctx.sandbox.fetch;
      let release;
      const paths = {poll: "/api/council/async/oldA", session: "/api/sessions/oldA", votes: "/api/sessions/oldA/votes"};
      ctx.sandbox.fetch = (path, opts) => {
        let response;
        if (path === paths.poll) response = makeResponse(200, {status: "failed", error_code: "old_a_error"});
        else if (path === paths.session) response = makeResponse(200, Object.assign({}, COMPLETED, {id: "oldA"}));
        else if (path === paths.votes) response = makeResponse(200, {n_voters: 0});
        else return base(path, opts);
        if (path === paths[stage]) return new Promise(resolve => {release = () => resolve(response);});
        return Promise.resolve(response);
      };
      const older = vm.runInContext("pollBackground('oldA')", ctx.context);
      await new Promise(r => setImmediate(r));
      fail.unless(typeof release === "function", "older request not suspended at " + stage);
      const newer = vm.runInContext("pollBackground('newB')", ctx.context);
      await drive(ctx, newer);
      const phase = ctx.document.getElementById("phase").textContent;
      const footprint = ctx.document.getElementById("footprint").textContent;
      fail.unless(!footprint.includes("old_a_error"), "older poll error contaminated newer result");
      const url = ctx.location.search;
      release();
      await drive(ctx, older);
      fail.unless(ctx.location.search === url && url === "?session=newB", "older observer changed URL: " + ctx.location.search);
      fail.unless(ctx.document.getElementById("phase").textContent === phase, "older observer changed phase");
      fail.unless(ctx.document.getElementById("footprint").textContent === footprint, "older observer changed footprint");
      await assertNoLingeringPolling(ctx, fail);
    },
  })),
  {
    name: "reopen_blocks_duplicate_dispatch",
    cfg: () => ({search: "?session=reopen42", background: true,
      route: apiRouter({pollSeq: [{status: "running"}, {status: "completed"}], session: Object.assign({}, COMPLETED, {id: "reopen42"})})}),
    async run(ctx, fail) {
      fail.unless(ctx.document.getElementById("go").disabled, "reopen must own controls");
      await drive(ctx, ctx.document.getElementById("go").onclick());
      await drive(ctx, ctx.sandbox._reopenPromise);
      fail.unless(!ctx.state.requests.some(r => r.method === "POST"), "duplicate handler bypassed disabled controls");
      fail.unless(ctx.location.search === "?session=reopen42", "reopen observation was replaced");
    },
  },
  {
    name: "metric_fallback_survives_reset",
    cfg: () => ({}),
    async run(ctx, fail) {
      vm.runInContext("renderSession({id:'legacy', status:'legacy_unverified', responses:[]}, null, 'legacy_unverified', {metric_status:'not_requested'})", ctx.context);
      fail.unless(ctx.document.getElementById("footprint").textContent.includes("convergence metric not_requested"), "reset lost metric fallback");
    },
  },
  ...[1, 2].map(round => ({
    name: "live_budget_skip_r" + round,
    cfg: () => ({}),
    async run(ctx, fail) {
      if (round === 2) vm.runInContext("handleEvent({type:'delta', member:'scholar', text:'Preserve R1 visible answer'})", ctx.context);
      vm.runInContext("handleEvent({type:'skip', member:'scholar', round:" + round + ", reason:'session_token_budget'})", ctx.context);
      fail.unless(ctx.document.getElementById("status-scholar").textContent === "skipped", "budget skip status invisible");
      fail.unless(vm.runInContext("cards.scholar.card.dataset.finished", ctx.context) === "1", "budget skip card unfinished");
      const body = ctx.document.getElementById("body-scholar").textContent;
      fail.unless(body.includes(round === 2 ? "Preserve R1 visible answer" : "session_token_budget"), "lost prior visible answer or skip reason");
    },
  })),
  {
    name: "bg_default_dispatch",
    cfg: () => ({
      background: true, question: "Q-default",
      route: apiRouter({ pollSeq: [{ status: "completed", total_tokens: 340, elapsed: 12.5 }], session: COMPLETED }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      const posts = ctx.state.requests.filter(r => r.method === "POST");
      fail.unless(posts.length === 1,
        "expected exactly one POST, got " + JSON.stringify(posts.map(r => r.path)));
      const post = posts[0] || { path: "", body: {} };
      fail.unless(post.path === "/api/council/async",
        "background dispatch went to " + post.path);
      fail.unless(!ctx.state.requests.some(r => r.path === "/api/council" || r.path === "/api/council/from-template"),
        "foreground endpoints must not be called in background mode");
      const b = post.body || {};
      fail.unless(b.question === "Q-default", "question missing: " + JSON.stringify(b));
      fail.unless(b.force_all === false && b.skip_round2 === false && b.skip_vote === false,
        "flags wrong: " + JSON.stringify(b));
      fail.unless(b.max_session_tokens === 0, "max_session_tokens wrong: " + JSON.stringify(b));
      fail.unless(!("template_id" in b),
        "template_id must be absent for auto-routed background runs");
      fail.unless(post.capability === CAP,
        "agoraFetch capability header not attached to dispatch: " + post.capability);
      fail.unless(ctx.document.getElementById("phase").textContent === "complete (background)",
        "phase=" + ctx.document.getElementById("phase").textContent);
      fail.unless(ctx.document.getElementById("go").disabled === false, "controls not restored");
      fail.unless(ctx.location.search === "?session=" + SID,
        "URL should hold only the session id: " + ctx.location.search);
      fail.unless(ctx.calls.history.length >= 1 &&
        ctx.calls.history.every(u => u === "?session=" + SID),
        "history.replaceState must write ONLY the session id, got: " +
        JSON.stringify(ctx.calls.history));
      fail.unless(!ctx.location.search.includes(CAP), "capability leaked into the URL");
      fail.unless(ctx.document.getElementById("session-link").href === "/api/sessions/" + SID,
        "session link missing");
      fail.unless(ctx.document.getElementById("footer").style.display === "flex", "footer hidden");
      fail.unless(String(ctx.document.getElementById("footprint").textContent).includes("background run"),
        "footprint=" + ctx.document.getElementById("footprint").textContent);
      fail.unless(String(ctx.document.getElementById("body-scholar").innerHTML)
        .includes("Regulate through a global body"),
        "stored response not rendered: " + ctx.document.getElementById("body-scholar").innerHTML);
      await assertNoLingeringPolling(ctx, fail);
    },
  },
  {
    name: "unsourced_terminal_keeps_completed_answer",
    cfg: () => ({}),
    async run(ctx, fail) {
      vm.runInContext(`
        handleEvent({type:'start',member:'arbiter',round:1});
        handleEvent({type:'delta',member:'arbiter',round:1,text:'Useful source-free synthesis'});
        handleEvent({type:'done',member:'arbiter',round:1,status:'completed'});
        handleEvent({type:'session_end',session_id:'plain',status:'completed'});
      `, ctx.context);
      const label = ctx.document.getElementById("answer-status").textContent;
      fail.unless(ctx.document.getElementById("answer-content").textContent.includes("Useful source-free"), "streamed synthesis lost");
      fail.unless(label.includes("Completed") && label.includes("answer completed") && !label.includes("unavailable"), "wrong unsourced outcome: " + label);
    },
  },
  {
    name: "partial_run_preserves_completed_answer_status",
    cfg: () => ({}),
    async run(ctx, fail) {
      const row = {member_id:"arbiter",round:1,status:"completed",text:"Completed member answer"};
      vm.runInContext("renderSession(" + JSON.stringify({id:"mixed",status:"partial",responses:[row]}) + ",null,'partial')", ctx.context);
      const replay = ctx.document.getElementById("answer-status").textContent;
      fail.unless(replay.includes("Session partial") && replay.includes("answer completed"), "replay conflated statuses: " + replay);
      vm.runInContext("handleEvent(" + JSON.stringify({type:"session_end",session_id:"mixed",status:"partial",citation_responses:[row]}) + ")", ctx.context);
      const live = ctx.document.getElementById("answer-status").textContent;
      fail.unless(live === replay, "live/replay summary diverged: " + live);
    },
  },
  {
    name: "unsourced_skipped_round_retains_answer",
    cfg: () => ({}),
    async run(ctx, fail) {
      vm.runInContext(`
        handleEvent({type:'start',member:'arbiter',round:1});
        handleEvent({type:'delta',member:'arbiter',round:1,text:'Round one retained'});
        handleEvent({type:'done',member:'arbiter',round:1,status:'completed'});
        handleEvent({type:'skip',member:'arbiter',phase:'vote'});
        handleEvent({type:'skip',member:'arbiter',round:2});
        handleEvent({type:'session_end',session_id:'retained',status:'partial'});
      `, ctx.context);
      const label = ctx.document.getElementById("answer-status").textContent;
      fail.unless(ctx.document.getElementById("answer-content").textContent.includes("Round one retained"), "answer erased by skip");
      fail.unless(label.includes("round 1 answer completed") && label.includes("round two skipped"), "retained outcome missing: " + label);
    },
  },
  {
    name: "background_results_failure_visible",
    cfg: () => {
      const base = apiRouter({pollSeq:[{status:"completed"}]});
      return {background:true,route:(path,method,requests) => path === "/api/sessions/" + SID
        ? makeResponse(503,{error:"stored results unavailable"}) : base(path,method,requests)};
    },
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      fail.unless(ctx.document.getElementById("run-feedback").textContent.includes("Saved results could not be loaded"), "saved-result error hidden");
      fail.unless(ctx.document.getElementById("answer-status").textContent.includes("results unavailable"), "answer status still waiting");
      fail.unless(ctx.document.getElementById("go").disabled === false, "controls not restored");
    },
  },
  {
    name: "checked_options_single_launch",
    cfg: () => ({skipR2:true, skipVote:true, forceAll:true, route:apiRouter({
      pollSeq:[{status:"completed"}], session:COMPLETED,
    })}),
    async run(ctx, fail) {
      fail.unless(!ctx.state.requests.some(r => r.method === "POST"), "options launched before Run analysis");
      await drive(ctx, ctx.document.getElementById("go").onclick());
      const posts = ctx.state.requests.filter(r => r.method === "POST");
      fail.unless(posts.length === 1, "expected one primary launch POST");
      fail.unless(posts[0].body.force_all && posts[0].body.skip_round2 && posts[0].body.skip_vote,
        "checked options were not sent: " + JSON.stringify(posts[0].body));
    },
  },
  {
    name: "answer_replay_uses_arbiter_and_citations",
    cfg: () => ({}),
    async run(ctx, fail) {
      const src = "src_0123456789abcdef";
      const report = {status:"checked", resolved_count:1, invalid_count:0, items:[{
        status:"resolved", source_id:src, source_name:"Brief <safe>", start_line:2, end_line:3,
      }]};
      vm.runInContext("renderSession(" + JSON.stringify({
        id:"answer1", status:"completed", sources:[{name:"<source>", text:"source"}],
        responses:[
          {member_id:"scholar", member_name:"Scholar", round:1, status:"completed", text:"Peer answer only"},
          {member_id:"arbiter", member_name:"Arbiter", round:1, status:"completed", text:"Council synthesis", citations:report},
        ],
      }) + ", null, 'completed')", ctx.context);
      fail.unless(ctx.document.getElementById("answer-content").textContent.includes("Council synthesis"), "Arbiter synthesis missing");
      fail.unless(!ctx.document.getElementById("answer-content").textContent.includes("Peer answer only"), "peer text was promoted to the answer");
      fail.unless(ctx.document.getElementById("answer-citations").children.length === 2, "mechanically resolved citation not attached to answer");
      fail.unless(ctx.document.getElementById("answer-status").textContent.includes("Completed"), "completed status missing");
    },
  },
  {
    name: "answer_unavailable_does_not_promote_peer_on_partial",
    cfg: () => ({}),
    async run(ctx, fail) {
      vm.runInContext("renderSession(" + JSON.stringify({
        id:"partial1", status:"partial", responses:[
          {member_id:"scholar", member_name:"Scholar", round:1, status:"completed", text:"Peer answer only"},
          {member_id:"arbiter", member_name:"Arbiter", round:1, status:"failed", text:""},
        ],
      }) + ", null, 'partial')", ctx.context);
      fail.unless(!ctx.document.getElementById("answer-content").textContent.includes("Peer answer only"), "peer text was promoted to the answer");
      fail.unless(ctx.document.getElementById("answer-status").textContent.includes("unavailable"), "missing final answer not labeled");
      fail.unless(ctx.document.getElementById("run-feedback").textContent.includes("partial"), "partial state not in persistent feedback");
    },
  },
  {
    name: "foreground_stop_during_source_read_does_not_post",
    cfg: () => ({}),
    async run(ctx, fail) {
      let finishRead;
      ctx.document.getElementById("source-files").files = [{name:"brief.txt", size:5,
        arrayBuffer:() => new Promise(resolve => { finishRead = () => resolve(new TextEncoder().encode("brief").buffer); })}];
      const running = ctx.document.getElementById("go").onclick();
      await new Promise(resolve => setImmediate(resolve));
      fail.unless(typeof finishRead === "function", "source read did not suspend");
      const handlers = ctx.document.getElementById("stop-run")._handlers.click || [];
      handlers[0]();
      finishRead();
      await drive(ctx, running);
      fail.unless(!ctx.state.requests.some(r => r.method === "POST"), "stop during source read still posted a run");
      fail.unless(ctx.document.getElementById("run-feedback").textContent.includes("Cancellation requested"), "stop explanation missing");
    },
  },
  {
    name: "bg_template_dispatch",
    cfg: () => ({
      background: true, template: "research", question: "Q-template",
      route: apiRouter({ pollSeq: [{ status: "completed", total_tokens: 340, elapsed: 12.5 }], session: COMPLETED }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      const posts = ctx.state.requests.filter(r => r.method === "POST");
      fail.unless(posts.length === 1,
        "expected exactly one POST, got " + JSON.stringify(posts.map(r => r.path)));
      const post = posts[0] || { path: "", body: {} };
      fail.unless(post.path === "/api/council/async",
        "template background dispatch went to " + post.path);
      fail.unless(!ctx.state.requests.some(r => r.path === "/api/council/from-template"),
        "template background must not hit the foreground template endpoint");
      const b = post.body || {};
      fail.unless(b.template_id === "research",
        "body.template_id must carry the curated council: " + JSON.stringify(b));
      fail.unless(b.question === "Q-template", "question missing: " + JSON.stringify(b));
      fail.unless(ctx.document.getElementById("phase").textContent === "complete (background)",
        "phase=" + ctx.document.getElementById("phase").textContent);
      fail.unless(ctx.location.search === "?session=" + SID,
        "URL should hold only the session id: " + ctx.location.search);
      await assertNoLingeringPolling(ctx, fail);
    },
  },
  {
    name: "bg_queued_running_completed",
    cfg: () => ({
      background: true,
      route: apiRouter({
        pollSeq: [
          { status: "queued" },
          { status: "running", started_at: Math.floor(Date.now() / 1000) - 2 },
          { status: "completed", total_tokens: 340, elapsed: 12.5 },
        ],
        session: COMPLETED,
      }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      const log = ctx.sandbox._phaseLog || [];
      fail.unless(log.some(l => l.indexOf("background · queued") === 0),
        "queued state never shown: " + JSON.stringify(log));
      fail.unless(log.some(l => l.indexOf("background · running") === 0),
        "running state never shown: " + JSON.stringify(log));
      fail.unless(ctx.document.getElementById("phase").textContent === "complete (background)",
        "phase=" + ctx.document.getElementById("phase").textContent);
      fail.unless(ctx.state.requests.filter(r => r.path.startsWith("/api/council/async/")).length === 3,
        "expected 3 poll requests for queued/running/completed");
      fail.unless(String(ctx.document.getElementById("body-scholar").innerHTML)
        .includes("Regulate through a global body"),
        "completed results not rendered");
      await assertNoLingeringPolling(ctx, fail);
    },
  },
  {
    name: "bg_partial_honest",
    cfg: () => ({
      background: true,
      route: apiRouter({ pollSeq: [{ status: "partial", total_tokens: 120, elapsed: 3.2 }], session: PARTIAL }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      const phase = ctx.document.getElementById("phase").textContent;
      fail.unless(phase === "partial (background)", "phase=" + phase);
      fail.unless(phase.indexOf("complete") === -1,
        "partial run must not read as complete: " + phase);
      fail.unless(String(ctx.document.getElementById("footprint").textContent).includes("partial"),
        "footprint hides the partial status: " + ctx.document.getElementById("footprint").textContent);
      fail.unless(String(ctx.document.getElementById("body-scholar").innerHTML)
        .includes("Regulate through a global body"),
        "usable partial answers must still render");
      fail.unless(ctx.calls.markedParse.some(s => s.includes("Regulate through a global body")),
        "stored text must go through the sanitizer pipeline (marked.parse)");
      fail.unless(ctx.calls.sanitize.length >= 1, "DOMPurify.sanitize never called for stored text");
      fail.unless(ctx.document.getElementById("status-arbiter").textContent === "failed",
        "failed member must not read done: " + ctx.document.getElementById("status-arbiter").textContent);
      const arb = String(ctx.document.getElementById("body-arbiter").innerHTML);
      fail.unless(arb.includes("no visible answer") && arb.includes("provider_unreachable"),
        "failed member body not honest: " + arb);
      fail.unless(ctx.document.getElementById("export-link").href === "/api/sessions/" + SID + "/export.md",
        "partial runs must keep the export link: " + ctx.document.getElementById("export-link").href);
      fail.unless(ctx.document.getElementById("session-link").href === "/api/sessions/" + SID,
        "partial runs must keep the session link");
      fail.unless(ctx.document.getElementById("footer").style.display === "flex", "footer hidden");
      fail.unless(ctx.document.getElementById("go").disabled === false, "controls not restored");
      await assertNoLingeringPolling(ctx, fail);
    },
  },
  {
    name: "bg_failed_honest",
    cfg: () => ({
      background: true,
      route: apiRouter({ pollSeq: [{ status: "failed", error_code: "provider_unreachable" }], session: FAILED }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      fail.unless(ctx.document.getElementById("phase").textContent === "failed (background)",
        "phase=" + ctx.document.getElementById("phase").textContent);
      fail.unless(String(ctx.document.getElementById("footprint").textContent)
        .includes("provider_unreachable"),
        "error_code not surfaced: " + ctx.document.getElementById("footprint").textContent);
      const ffp = String(ctx.document.getElementById("footprint").textContent);
      fail.unless(ffp.includes("tokens unknown") && ffp.includes("elapsed unknown"),
        "null totals must be labeled, not shown as zero: " + ffp);
      fail.unless(ctx.document.getElementById("session-link").href === "/api/sessions/" + SID,
        "session link must survive a failed run: " + ctx.document.getElementById("session-link").href);
      fail.unless(ctx.document.getElementById("footer").style.display === "flex",
        "footer hidden after failure — session link lost");
      fail.unless(ctx.document.getElementById("go").disabled === false, "controls not restored");
      await assertNoLingeringPolling(ctx, fail);
    },
  },
  {
    name: "bg_queue_http_error",
    cfg: () => ({
      background: true,
      route: apiRouter({ queueStatus: 500, queueBody: { error: "queue down" } }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      fail.unless(ctx.document.getElementById("phase").textContent === "background error",
        "phase=" + ctx.document.getElementById("phase").textContent);
      fail.unless(String(ctx.document.getElementById("footprint").textContent).includes("queue down"),
        "queue failure message lost: " + ctx.document.getElementById("footprint").textContent);
      fail.unless(ctx.document.getElementById("go").disabled === false,
        "controls not restored after a failed background queue");
      fail.unless(ctx.location.search === "", "no session exists — URL must stay clean: " + ctx.location.search);
      fail.unless(ctx.state.requests.filter(r => r.path.startsWith("/api/council/async/")).length === 0,
        "must not poll a run that never queued");
    },
  },
  {
    name: "bg_poll_http_failure_bounded",
    cfg: () => ({
      background: true,
      route: apiRouter({ pollStatus: 500, pollBody: { error: "poll boom" } }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      fail.unless(ctx.document.getElementById("phase").textContent === "background poll failed",
        "phase=" + ctx.document.getElementById("phase").textContent);
      const polls = ctx.state.requests.filter(r => r.path.startsWith("/api/council/async/")).length;
      fail.unless(polls === 3,
        "poll HTTP failures must be bounded at 3, saw " + polls);
      fail.unless(String(ctx.document.getElementById("footprint").textContent).includes("poll boom"),
        "poll failure message lost: " + ctx.document.getElementById("footprint").textContent);
      fail.unless(ctx.document.getElementById("run-feedback").textContent.includes("poll boom"), "persistent poll error missing");
      fail.unless(ctx.document.getElementById("answer-status").textContent.includes("results unavailable"), "poll error leaves answer waiting");
      fail.unless(ctx.document.getElementById("session-link").href === "/api/sessions/" + SID,
        "session link must survive poll failures");
      fail.unless(ctx.document.getElementById("go").disabled === false,
        "controls not restored after poll failure");
      await assertNoLingeringPolling(ctx, fail);
    },
  },
  {
    name: "bg_unknown_status_stops",
    cfg: () => ({
      background: true,
      route: apiRouter({ pollSeq: [{ status: "mystery", total_tokens: 1 }] }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      fail.unless(String(ctx.document.getElementById("phase").textContent).includes("mystery"),
        "unknown status must be surfaced: " + ctx.document.getElementById("phase").textContent);
      const polls = ctx.state.requests.filter(r => r.path.startsWith("/api/council/async/")).length;
      fail.unless(polls === 1, "polling must stop on unknown status, saw " + polls + " polls");
      fail.unless(ctx.document.getElementById("go").disabled === false, "controls not restored");
      await assertNoLingeringPolling(ctx, fail);
    },
  },
  {
    name: "fg_eof_not_complete",
    cfg: () => ({
      background: false,
      route: apiRouter({ fgSse: sse(fgBase(SID)) }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      const phase = ctx.document.getElementById("phase").textContent;
      fail.unless(phase === "stream ended — no terminal status",
        "phase=" + phase);
      fail.unless(phase.indexOf("complete") === -1,
        "foreground EOF without session_end must not read complete: " + phase);
      fail.unless(!vm.runInContext("Boolean(window._sessionEndSeen)", ctx.context),
        "client believed a terminal event arrived when none did");
      fail.unless(ctx.document.getElementById("go").disabled === false,
        "controls not restored after foreground EOF");
      fail.unless(ctx.document.getElementById("session-link").href === "/api/sessions/" + SID,
        "session link must be retained on EOF");
      fail.unless(String(ctx.document.getElementById("body-scholar").innerHTML)
        .includes("Regulate globally."),
        "streamed text lost on EOF");
    },
  },
  {
    name: "fg_session_end_terminal",
    cfg: () => ({
      background: false,
      route: apiRouter({
        fgSse: sse(fgBase(SID).concat([{
          type: "session_end", session_id: SID, status: "partial",
          error_code: null, total_tokens: 260, elapsed: 7.2,
          metric_status: "unavailable",
        }])),
      }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      fail.unless(ctx.document.getElementById("phase").textContent === "partial",
        "session_end must set the terminal phase: " + ctx.document.getElementById("phase").textContent);
      fail.unless(ctx.location.search === "?session=" + SID,
        "URL should hold only the session id: " + ctx.location.search);
      fail.unless(!ctx.location.search.includes(CAP), "capability leaked into the URL");
      const fp = String(ctx.document.getElementById("footprint").textContent);
      fail.unless(fp.includes("partial"), "footprint hides terminal status: " + fp);
      fail.unless(fp.includes("convergence metric unavailable"),
        "metric_status absence not labeled: " + fp);
      fail.unless(ctx.document.getElementById("go").disabled === false, "controls not restored");
      fail.unless(ctx.document.getElementById("session-link").href === "/api/sessions/" + SID,
        "session link missing after session_end");
    },
  },
  {
    name: "fg_metric_unavailable_labeled",
    cfg: () => ({
      background: false,
      route: apiRouter({
        fgSse: sse(fgBase(SID).concat([
          { type: "metric_unavailable", metric_status: "unavailable" },
          { type: "session_end", session_id: SID, status: "completed",
            error_code: null, total_tokens: 40, elapsed: 1.5,
            metric_status: "unavailable" },
        ])),
      }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      fail.unless(ctx.document.getElementById("phase").textContent === "complete",
        "phase=" + ctx.document.getElementById("phase").textContent);
      const fp = String(ctx.document.getElementById("footprint").textContent);
      fail.unless(fp.includes("convergence metric unavailable"),
        "metric_unavailable not labeled: " + fp);
    },
  },
  {
    name: "member_end_honest",
    cfg: () => ({
      background: false,
      route: apiRouter({
        fgSse: sse([
          { type: "session", session_id: SID },
          { type: "classify", intent: "test intent", route: ["scholar", "arbiter"],
            members: { scholar: { name: "Scholar", role: "Long context" } } },
          { type: "start", member: "scholar", round: 1 },
          { type: "member_end", member: "scholar", status: "failed",
            text: "", answer_kind: "no_visible_answer",
            error_code: "provider_unreachable", round: 1, tokens: 0 },
          { type: "session_end", session_id: SID, status: "partial",
            error_code: null, total_tokens: 0, elapsed: 1.0,
            metric_status: "not_requested" },
        ]),
      }),
    }),
    async run(ctx, fail) {
      await drive(ctx, ctx.document.getElementById("go").onclick());
      fail.unless(ctx.document.getElementById("status-scholar").textContent === "failed",
        "member_end failure must not read done: " +
        ctx.document.getElementById("status-scholar").textContent);
      const body = String(ctx.document.getElementById("body-scholar").innerHTML);
      fail.unless(body.includes("no visible answer") && body.includes("provider_unreachable"),
        "member_end body not honest: " + body);
      fail.unless(ctx.document.getElementById("phase").textContent === "partial",
        "phase=" + ctx.document.getElementById("phase").textContent);
    },
  },
  {
    name: "reopen_from_url",
    cfg: () => ({
      search: "?session=reopen42",
      route: apiRouter({
        pollSeq: [{ status: "completed", total_tokens: 99, elapsed: 5 }],
        session: Object.assign({}, COMPLETED, { id: "reopen42" }),
      }),
    }),
    async run(ctx, fail) {
      fail.unless(Boolean(ctx.sandbox._reopenPromise),
        "page never started reopening the session from ?session=");
      await drive(ctx, ctx.sandbox._reopenPromise);
      fail.unless(!ctx.state.requests.some(r => r.method === "POST"),
        "reopen must poll, never re-queue: " +
        JSON.stringify(ctx.state.requests.filter(r => r.method === "POST").map(r => r.path)));
      fail.unless(ctx.state.requests.some(r => r.path === "/api/council/async/reopen42"),
        "reopen must poll /api/council/async/reopen42");
      fail.unless(ctx.document.getElementById("phase").textContent === "complete (saved session)",
        "phase=" + ctx.document.getElementById("phase").textContent);
      fail.unless(ctx.document.getElementById("session-link").href === "/api/sessions/reopen42",
        "session link missing on reopen");
      fail.unless(ctx.location.search === "?session=reopen42",
        "reopen must keep the session id in the URL: " + ctx.location.search);
      fail.unless(!ctx.location.search.includes(CAP), "capability leaked into the URL");
      fail.unless(ctx.document.getElementById("go").disabled === false, "controls not restored");
      await assertNoLingeringPolling(ctx, fail);
    },
  },
];

// M1.3 scenarios reuse the actual shipped JS/DOM adapter, not source assertions.
const BALLOT = {type:"voting_tally", eligible_candidate_ids:["sage","arbiter"],
  names:{sage:"The Pragmatist",arbiter:"The Synthesist"}, ballot_version:1,
  ballot_status:"verified", plurality:{arbiter:1}, borda:{arbiter:2},
  matrix:{sage:["arbiter"]}, n_voters:1, leader:"arbiter", consensus:"clear"};
SCENARIOS.push(
  {name:"ballot_eligible_template_buttons", cfg:()=>({}), async run(ctx,fail){
    ctx.sandbox.ballot=BALLOT;
    vm.runInContext("handleEvent(ballot)",ctx.context);
    const labels=ctx.document.getElementById("vote-buttons").children.map(b=>b.textContent);
    fail.unless(JSON.stringify(labels)===JSON.stringify(["The Pragmatist","The Synthesist"]), "buttons must use only eligible template names: "+JSON.stringify(labels));
  }},
  {name:"ballot_empty_is_none", cfg:()=>({}), async run(ctx,fail){
    ctx.sandbox.ballot=Object.assign({},BALLOT,{eligible_candidate_ids:[],matrix:{},plurality:{},borda:{},leader:null,n_voters:0,consensus:"none"});
    vm.runInContext("handleEvent(ballot)",ctx.context);
    fail.unless(ctx.document.getElementById("vote-buttons").children.length===0,"empty eligibility must have no human buttons");
    fail.unless(ctx.document.getElementById("vote-tally").innerHTML.includes("No eligible answers"),"zero candidates must not read as a split or winner");
  }},
  {name:"ballot_unverified_no_controls", cfg:()=>({}), async run(ctx,fail){
    ctx.sandbox.ballot=Object.assign({},BALLOT,{ballot_status:"unverified",ballot_version:0,eligible_candidate_ids:[],matrix:{},plurality:{},borda:{},leader:null,n_voters:0,consensus:"none"});
    vm.runInContext("handleEvent(ballot)",ctx.context);
    fail.unless(ctx.document.getElementById("vote-buttons").children.length===0,"legacy eligibility must not be certified");
    fail.unless(ctx.document.getElementById("vote-tally").innerHTML.includes("unverified"),"legacy ballot caveat missing");
  }},
  {name:"ballot_rejections_visible", cfg:()=>({}), async run(ctx,fail){
    vm.runInContext("handleEvent({type:'vote_invalid',voter:'sage',raw:'SECRET_DIAGNOSTIC'}); handleEvent({type:'vote_error',voter:'moderator',error:'SECRET_DIAGNOSTIC'})",ctx.context);
    const notes=ctx.document.getElementById('vote-detail').children.map(el=>el.textContent).join(' ');
    fail.unless(notes.includes('Invalid ballot — not counted') && notes.includes('Vote unavailable — not counted'),'rejected and unavailable ballots must be visible');
    fail.unless(!notes.includes('SECRET_DIAGNOSTIC'),'raw diagnostics must not be rendered');
  }},
  {name:"ballot_missing_replay_visible", cfg:()=>({}), async run(ctx,fail){
    ctx.sandbox.ballot=Object.assign({},BALLOT,{matrix:{},plurality:{},borda:{},n_voters:0,leader:null,consensus:'none',unavailable_voter_ids:['sage']});
    vm.runInContext('handleEvent(ballot)',ctx.context);
    fail.unless(ctx.document.getElementById('vote-tally').innerHTML.includes('No counted peer ballot: The Pragmatist'),'replay must show absent peer ballots, not only totals');
  }},
  {name:"human_vote_old_session_cannot_mutate_new", cfg:()=>({}), async run(ctx,fail){
    let release;
    const base=apiRouter({});
    ctx.sandbox.fetch=makeFetch(ctx.state,(p,m,r)=>p==="/api/sessions/oldVote/vote" ? new Promise(resolve=>{release=resolve;}) : base(p,m,r));
    vm.runInContext("window._currentSessionId='oldVote'",ctx.context);
    const old=vm.runInContext("castVote('sage')",ctx.context);
    await new Promise(r=>setImmediate(r));
    vm.runInContext("displayGeneration++; window._currentSessionId='newVote'",ctx.context);
    ctx.document.getElementById("vote-status").textContent="new observation";
    ctx.document.getElementById("vote-tally").innerHTML="new tally";
    release(makeResponse(200,{ok:true}));
    await drive(ctx,old);
    fail.unless(ctx.document.getElementById("vote-status").textContent==="new observation","late old vote status contaminated new session");
    fail.unless(ctx.document.getElementById("vote-tally").innerHTML==="new tally","late old vote tally contaminated new session");
    fail.unless(!ctx.state.requests.some(r=>r.path==="/api/sessions/newVote/votes"),"old vote refreshed the wrong session");
  }}
);

// --------------------------------------------------------------------- main
async function runScenario(def) {
  const failures = [];
  const fail = msg => failures.push(String(msg));
  fail.unless = (cond, msg) => { if (!cond) failures.push(String(msg)); };
  const ctx = makeSandbox(def.cfg());
  try {
    vm.runInContext(js, ctx.context, { filename: "agora-inline-ui.js" });
  } catch (e) {
    return { name: def.name, passed: false,
      failures: ["script load threw: " + ((e && e.stack) || e)], evidence: {} };
  }
  try {
    vm.runInContext(
      "window._phaseLog = []; (function(){ const orig = setPhase;"
      + " setPhase = function(l){ window._phaseLog.push(String(l)); return orig(l); }; })()",
      ctx.context);
  } catch (e) {
    failures.push("setPhase spy failed: " + e);
  }
  try {
    await def.run(ctx, fail);
  } catch (e) {
    failures.push("scenario threw: " + ((e && e.stack) || e));
  }
  let evidence = {};
  try { evidence = evidenceOf(ctx); } catch (e) { /* evidence is best-effort */ }
  return { name: def.name, passed: failures.length === 0, failures, evidence };
}

(async () => {
  const defs = SCENARIOS.filter(d => !only || d.name === only);
  if (!defs.length) {
    console.error("unknown scenario: " + only);
    process.exit(2);
  }
  const out = [];
  for (const d of defs) out.push(await runScenario(d));
  console.log(JSON.stringify({ scenarios: out }));
  process.exit(out.every(s => s.passed) ? 0 : 1);
})().catch(e => {
  console.error("harness crashed:", e);
  process.exit(1);
});
