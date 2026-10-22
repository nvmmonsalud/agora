"""Browser views; served behavior is unchanged by this module extraction."""

HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Agora — council of independent models</title>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/dompurify@3/dist/purify.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/highlight.min.js"></script>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.11.1/styles/github-dark.min.css">
<style>
:root {
  /* Surfaces. On dark surfaces shadows are nearly invisible, so depth comes from
     a luminance ladder plus hairline borders -- not from shadow darkness. */
  --void: #08090a;   /* page canvas */
  --s1:   #0f1011;   /* cards */
  --s2:   #161718;   /* elevated panels */
  --s3:   #1c1d20;   /* interactive tint / hover */
  --line:   #23252a;
  --line-2: #303338;
  /* Text. Never pure white -- on a near-black canvas #fff is harsh and flat. */
  --text:      #f7f8f8;
  --text-body: #d4d7dc;
  --text-2:    #8a8f98;
  --text-3:    #5c6169;
  /* ONE accent, reserved for interactive state and the live signal. Never a
     decorative fill, never a gradient. Semantics live in two more colours that
     are only ever text or indicators. */
  --accent:   #6470e8;
  --accent-2: #8f97f2;
  --accent-bg: rgba(100,112,232,0.12);
  --warn:   #d9a441;
  --danger: #e5534b;
  /* Exactly three radii: controls, surfaces, badges. */
  --r1: 6px; --r2: 10px; --r3: 999px;
  --mono: ui-monospace, "SF Mono", SFMono-Regular, Menlo, monospace;
  --sans: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
}
* { box-sizing: border-box; }
body {
  margin: 0 auto; max-width: 1320px; padding: 40px 32px 72px;
  background: var(--void); color: var(--text-body);
  font-family: var(--sans); font-size: 14px; line-height: 1.55;
  font-feature-settings: "cv01", "ss03";
  -webkit-font-smoothing: antialiased;
}
h1 { font-size: 19px; font-weight: 560; letter-spacing: -0.021em; color: var(--text); margin: 0; }
h3 { font-size: 13px; font-weight: 560; letter-spacing: -0.006em; color: var(--text); margin: 0; }
a { color: var(--accent-2); text-decoration: none; }
a:hover { color: var(--text); }
/* Mono earns its place on metadata and identifiers -- not on prose. */
.eyebrow, .k, th {
  font-family: var(--mono); font-size: 10.5px; font-weight: 500;
  letter-spacing: 0.08em; text-transform: uppercase; color: var(--text-3);
}
.masthead { display: flex; align-items: flex-start; justify-content: space-between; gap: 32px; }
.masthead .lede { font-size: 13px; color: var(--text-2); margin-top: 7px; max-width: 60ch; line-height: 1.6; }
.masthead .lede b { color: var(--text-body); font-weight: 520; }
.rail { display: flex; margin-top: 14px; }
.rail .step {
  font-family: var(--mono); font-size: 10.5px; letter-spacing: 0.06em; text-transform: uppercase;
  color: var(--text-3); padding: 5px 20px 0 0; border-top: 1px solid var(--line);
  transition: color .12s ease, border-color .12s ease;
}
.rail .step.on, .rail .step.active { color: var(--accent-2); border-top-color: var(--accent); }
.rail .step.past { color: var(--text-2); }
.rail-status { font-family: var(--mono); font-size: 10.5px; color: var(--text-2); text-align: right; padding-top: 2px; white-space: nowrap; }
textarea {
  width: 100%; min-height: 84px; margin-top: 22px; padding: 12px 14px; resize: vertical;
  background: var(--s1); color: var(--text); font-family: var(--sans);
  font-size: 14px; line-height: 1.6; border: 1px solid var(--line); border-radius: var(--r1);
}
textarea::placeholder { color: var(--text-3); }
input, select {
  background: var(--s1); color: var(--text); border: 1px solid var(--line);
  border-radius: var(--r1); padding: 8px 10px; font-family: var(--sans); font-size: 13px;
}
textarea:focus, input:focus, select:focus, button:focus-visible, a:focus-visible {
  outline: none; border-color: var(--accent); box-shadow: 0 0 0 3px var(--accent-bg);
}
.controls { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 12px; }
button {
  font-family: var(--sans); font-size: 13px; font-weight: 520; letter-spacing: -0.005em;
  padding: 8px 13px; border-radius: var(--r1); cursor: pointer;
  border: 1px solid var(--line-2); background: transparent; color: var(--text-body);
  transition: background .12s ease, border-color .12s ease, color .12s ease;
}
button:hover:not(:disabled) { background: var(--s3); color: var(--text); border-color: #3a3d43; }
button:disabled { opacity: .45; cursor: not-allowed; }
/* Exactly one primary action, so it actually reads as primary. */
#go { background: var(--accent); border-color: var(--accent); color: #fff; font-weight: 540; padding: 8px 16px; }
#go:hover:not(:disabled) { background: #5560d8; border-color: #5560d8; color: #fff; }
.toolbar-sep { width: 1px; height: 20px; background: var(--line); margin: 0 3px; }
.link-group { margin-left: auto; display: flex; gap: 6px; }
.check { display: flex; align-items: center; gap: 6px; font-size: 12.5px; color: var(--text-2); cursor: pointer; }
.check input { accent-color: var(--accent); padding: 0; }
.footnote { font-size: 12px; color: var(--text-3); margin-top: 10px; min-height: 15px; }
.panel { background: var(--s2); border: 1px solid var(--line); border-radius: var(--r2); padding: 15px 16px; margin-top: 12px; }
#classify { display: none; }
#classify.show { display: flex; flex-wrap: wrap; gap: 6px 32px; align-items: baseline; }
.kv { display: flex; flex-direction: column; gap: 3px; }
.kv .v { font-size: 13px; color: var(--text-body); }
.panel-head { display: flex; align-items: baseline; justify-content: space-between; gap: 16px; margin-bottom: 12px; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(400px, 1fr)); gap: 10px; margin-top: 18px; align-items: start; }
/* No min-height: card height is content-driven, so cards differ from each other
   instead of all matching a template. Uniform sizing flattens hierarchy. */
.card { background: var(--s1); border: 1px solid var(--line); border-radius: var(--r2); padding: 13px 15px 14px; }
.card.active { border-color: var(--line-2); background: var(--s2); }
.card.done { border-color: var(--line); opacity: 1; }
.card.skipped { opacity: .38; }
/* The Arbiter delivers the verdict -- give it the full width so the page has a
   focal point. */
.card.verdict { grid-column: 1 / -1; }
.card.verdict .body { font-size: 14.5px; }
/* The Herald only routes; it never speaks, so it stays recessive. */
.card.router .mark, .card.router .name { color: var(--text-2); }
.head { display: flex; align-items: center; gap: 8px; }
.mark {
  width: 20px; height: 20px; flex: 0 0 20px; display: grid; place-items: center;
  background: var(--s3); border: 1px solid var(--line); border-radius: 4px;
  font-family: var(--mono); font-size: 10px; color: var(--text-2);
}
.name { font-size: 13.5px; font-weight: 550; letter-spacing: -0.012em; color: var(--text); }
.role { font-size: 11.5px; color: var(--text-3); }
.status { margin-left: auto; font-family: var(--mono); font-size: 10px; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-3); }
.status.live { color: var(--accent-2); }
.status.live::before {
  content: ""; display: inline-block; width: 5px; height: 5px; border-radius: 50%;
  background: var(--accent); margin-right: 5px; vertical-align: 1px;
  animation: pulse 1.4s ease-in-out infinite;
}
@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: .25; } }
.status.wait { color: var(--warn); }
.status.err { color: var(--danger); }
/* Prose is sans. This is the single biggest tell in the old UI -- mono prose
   reads as a terminal pastiche, not a document. */
.body { margin-top: 9px; font-size: 13.5px; line-height: 1.62; color: var(--text-body); }
.body.empty { color: var(--text-3); }
.body > :first-child { margin-top: 0; }
.body > :last-child { margin-bottom: 0; }
.body code, .thinking { font-family: var(--mono); }
.body code { font-size: 12px; background: var(--s3); padding: 1px 5px; border-radius: 4px; }
.body pre { background: var(--void); border: 1px solid var(--line); border-radius: var(--r1); padding: 10px 12px; overflow-x: auto; }
.body pre code { background: none; padding: 0; font-size: 12px; line-height: 1.5; }
.body h1, .body h2, .body h3 { font-size: 13.5px; font-weight: 560; color: var(--text); margin: 14px 0 6px; letter-spacing: -0.006em; }
.body ul, .body ol { padding-left: 18px; margin: 8px 0; }
.body li { margin: 3px 0; }
.body table { border-collapse: collapse; font-size: 12.5px; margin: 10px 0; }
.body th, .body td { border: 1px solid var(--line); padding: 4px 8px; }
.body blockquote { margin: 10px 0; padding-left: 12px; border-left: 2px solid var(--line-2); color: var(--text-2); }
/* Round 2 is a labelled section inside the same card -- never a nested card. */
.round2 { margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--line); }
.round2 .k { display: block; margin-bottom: 5px; }
.thinking { margin-top: 10px; padding-top: 9px; border-top: 1px dashed var(--line); color: var(--text-3); font-size: 12px; line-height: 1.5; white-space: pre-wrap; }
.meta { margin-top: 10px; font-family: var(--mono); font-size: 10.5px; color: var(--text-3); font-variant-numeric: tabular-nums; letter-spacing: 0.02em; }
table { border-collapse: collapse; width: 100%; }
th { text-align: left; padding: 0 12px 7px 0; border-bottom: 1px solid var(--line); }
td { padding: 7px 12px 7px 0; border-bottom: 1px solid var(--line); font-size: 13px; color: var(--text-body); }
tr:last-child td { border-bottom: 0; }
.num, td.num { font-family: var(--mono); font-variant-numeric: tabular-nums; font-size: 12px; color: var(--text-2); }
.badge { display: inline-block; font-family: var(--mono); font-size: 10.5px; letter-spacing: 0.03em;
  color: var(--text-2); background: var(--s3); border: 1px solid var(--line);
  border-radius: var(--r3); padding: 1px 8px; margin-right: 4px; }
.badge.on { color: var(--accent-2); border-color: rgba(100,112,232,.4); background: var(--accent-bg); }
.tally-bar { height: 4px; background: var(--s3); border-radius: 2px; overflow: hidden; margin-top: 3px; }
.tally-bar > i { display: block; height: 100%; background: var(--accent); }
/* The convergence number is the product's one headline statistic -- it gets scale. */
.verdict-num { font-family: var(--mono); font-size: 30px; font-weight: 500; letter-spacing: -0.02em; color: var(--text); font-variant-numeric: tabular-nums; }
.verdict-arrow { color: var(--text-3); padding: 0 10px; font-size: 18px; }
.dir-up { color: var(--accent-2); } .dir-down { color: var(--warn); } .dir-flat { color: var(--text-3); }
.caveat { font-size: 11.5px; color: var(--text-3); margin-top: 10px; line-height: 1.55; }
.footer { display: flex; align-items: center; gap: 16px; margin-top: 26px; padding-top: 16px; border-top: 1px solid var(--line); font-size: 13px; }
.session-id { font-family: var(--mono); font-size: 11.5px; color: var(--text-3); margin-left: auto; }
.scroll-x { overflow-x: auto; }
@media (prefers-reduced-motion: reduce) { * { transition: none !important; animation: none !important; } }
</style>
</head>
<body>
<div class="masthead">
  <div>
    <div class="eyebrow">Council of independent models</div>
    <h1>Agora</h1>
    <div class="lede">Multi-round deliberation across a council of independent models. The free tier
      allows <b>one concurrent request</b>, so members answer in turn — a round pair takes 2–4 minutes.</div>
    <div class="rail" id="rail">
      <span class="step" id="step-route">01 route</span>
      <span class="step" id="r1-pill">02 round 1</span>
      <span class="step" id="step-vote">03 vote</span>
      <span class="step" id="r2-pill">04 round 2</span>
      <span class="step" id="step-verdict">05 verdict</span>
    </div>
  </div>
  <div class="rail-status" id="phase">idle</div>
</div>

<textarea id="q" maxlength="10000">Should AGI be regulated by a global body, and if so, how?</textarea>
<div class="controls">
  <input type="file" id="img" accept="image/png,image/jpeg,image/webp" style="display:none">
  <button id="imgBtn" class="alt">Add image</button>
  <span id="imgStatus" class="footnote" style="margin:0"></span>
  <input type="number" id="budget" placeholder="Soft token threshold (0 = off)" title="In-flight calls may overshoot; unknown usage is not a hard billing cap" min="0" step="500" style="width:168px">
  <select id="template" title="Curated council">
    <option value="">Council: auto-routed</option>
  </select>
  <label id="bgLabel" class="check" title="Queue the deliberation and close the tab. Useful when the council takes minutes.">
    <input type="checkbox" id="bgRun"> Background
  </label>
  <span class="toolbar-sep"></span>
  <button id="go">Convene</button>
  <button id="forceAll" class="alt">Force all</button>
  <button id="skipR2" class="alt">Skip round 2</button>
  <button id="skipVote" class="alt">Skip vote</button>
  <span class="link-group">
    <a href="/sessions" target="_blank"><button class="alt">Sessions</button></a>
    <a href="/stats" target="_blank"><button class="alt">Stats</button></a>
  </span>
</div>

<div id="template-desc" class="footnote"></div>

<div class="panel" id="classify">
  <div class="kv"><span class="k">Intent</span><span class="v" id="kv-intent">—</span></div>
  <div class="kv"><span class="k">Route</span><span class="v" id="kv-route"></span></div>
  <div id="kv-image" style="display:none"><img id="imgPreview" style="max-width:200px;max-height:120px;border-radius:var(--r1);border:1px solid var(--line)"></div>
</div>

<div class="panel" id="voting-panel" style="display:none">
  <div class="panel-head"><h3>Council vote</h3></div>
  <div id="vote-tally"></div>
  <div id="vote-detail" style="margin-top:14px"></div>
  <div id="human-vote" style="margin-top:16px;padding-top:14px;border-top:1px solid var(--line)">
    <div class="k">Cast your vote</div>
    <div id="vote-buttons" style="margin-top:8px;display:flex;flex-wrap:wrap;gap:6px"></div>
    <input type="text" id="vote-reason" maxlength="2000" placeholder="Why? (optional)" style="margin-top:8px;width:100%">
    <div id="vote-status" class="footnote" style="margin:0"></div>
  </div>
</div>

<div class="panel" id="consensus-panel" style="display:none">
  <div class="panel-head"><h3>Convergence</h3></div>
  <div id="consensus-body"></div>
</div>

<div class="grid" id="grid"></div>

<div class="footer" id="footer" style="display:none">
  <a id="export-link" target="_blank">Export markdown</a>
  <a id="session-link" target="_blank">Session JSON</a>
  <span id="footprint" class="footnote" style="margin:0"></span>
  <span class="session-id" id="session-id"></span>
</div>

<script>
// This adapter is embedded in the served UI. Never persist a launch capability.
const agoraFetch = (() => {
  let capabilityPromise = null;
  const bootstrap = () => {
    if (!capabilityPromise) {
      capabilityPromise = fetch('/api/local-capability', {
        headers: {'X-Agora-Bootstrap': '1'},
        credentials: 'same-origin', redirect: 'error', cache: 'no-store',
      }).then(async response => {
        if (!response.ok) throw new Error('Local authorization failed. Open Agora at its loopback address.');
        const body = await response.json();
        if (typeof body.token !== 'string' || !body.token) throw new Error('Missing local capability.');
        return body.token;
      }).catch(error => { capabilityPromise = null; throw error; });
    }
    return capabilityPromise;
  };
  return async (resource, options = {}) => {
    const url = new URL(resource, location.origin);
    if (url.origin !== location.origin) throw new Error('Agora requests must stay same-origin.');
    const send = async () => {
      const headers = new Headers(options.headers || {});
      headers.set('X-Agora-Capability', await bootstrap());
      return fetch(url.pathname + url.search, {
        ...options, headers, credentials: 'same-origin', redirect: 'error', cache: 'no-store',
      });
    };
    let response = await send();
    if (response.status === 403) {
      const error = await response.clone().json().catch(() => ({}));
      // A boundary refusal happens BEFORE side effects, so one retry after a
      // process restart is safe. Don't retry Origin or application refusals.
      if (typeof error.error === 'string' && error.error.startsWith('local capability required;')) {
        capabilityPromise = null;
        response = await send();
      }
    }
    return response;
  };
})();

marked.setOptions({
  breaks: true,
  gfm: true,
  highlight: function(code, lang) {
    if (lang && hljs.getLanguage(lang)) {
      return hljs.highlight(code, { language: lang }).value;
    }
    return hljs.highlightAuto(code).value;
  }
});
DOMPurify.addHook('afterSanitizeAttributes', function(node) {
  if (node.tagName === 'A') {
    node.setAttribute('target', '_blank');
    node.setAttribute('rel', 'noopener noreferrer');
  }
});
// The mark is a monogram, not an emoji. Emoji-as-iconography is the first thing
// that makes an interface read as machine-generated.
const mark = n => (n || "?").replace(/^The\\s+/i, "").trim().charAt(0).toUpperCase();

const council = [
  {id:"herald",    emoji:"⚡", name:"The Herald",   role:"Classifies"},
  {id:"scholar",   emoji:"🔍", name:"The Scholar",  role:"Long context"},
  {id:"seer",      emoji:"👁️", name:"The Seer",     role:"Vision + code"},
  {id:"sage",      emoji:"🧠", name:"The Sage",     role:"Reasoning"},
  {id:"moderator", emoji:"🎭", name:"The Moderator",role:"Synthesis"},
  {id:"arbiter",   emoji:"👑", name:"The Arbiter",  role:"Final word"},
];

const grid = document.getElementById("grid");
const cards = {};
council.forEach(m => {
  const div = document.createElement("div");
  div.className = "card";
  if (m.id === "herald") div.classList.add("router");
  if (m.id === "arbiter") div.classList.add("verdict");
  div.id = "card-" + m.id;
  div.innerHTML = `
    <div class="head">
      <span class="mark">${mark(m.name)}</span>
      <span class="name">${m.name}</span>
      <span class="role">${m.role}</span>
      <span class="status" id="status-${m.id}" role="status" aria-live="polite">idle</span>
    </div>
    <div class="body empty" id="body-${m.id}" role="status" aria-live="polite" aria-atomic="false">awaiting...</div>
    <div class="thinking" id="think-${m.id}" style="display:none"></div>
    <div class="meta" id="meta-${m.id}"></div>
  `;
  grid.appendChild(div);
  cards[m.id] = {
    body: document.getElementById("body-"+m.id),
    think: document.getElementById("think-"+m.id),
    status: document.getElementById("status-"+m.id),
    meta: document.getElementById("meta-"+m.id),
    card: div,
    buffer: "",
  };
});

const r1Pill = document.getElementById("r1-pill");
const r2Pill = document.getElementById("r2-pill");

// Member output (reasons, fault lines) is model-generated text going into
// innerHTML, so it is untrusted exactly like user input.
function esc(s) {
  return String(s).replace(/[&<>"']/g, c =>
    ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
window._councilNames = {};
function nameOf(id) { return window._councilNames[id] || id; }

// --- Liveness: a 130s arbiter cold start must not look like a hang ---
const STARTED_AT = {};   // member id -> performance.now() when its turn began
const TTFT = {};         // member id -> ms until its first token
let PHASE = "idle";

const RAIL = ["step-route", "r1-pill", "step-vote", "r2-pill", "step-verdict"];
function setPhase(label) {
  PHASE = label;
  const el = document.getElementById("phase");
  if (el) el.textContent = label;
  const key = /classif|queu|load/.test(label) ? 0
            : /round 1/.test(label) ? 1
            : /voting|vote/.test(label) ? 2
            : /round 2/.test(label) ? 3
            : /verdict|synthesis|complete/.test(label) ? 4
            : -1;
  RAIL.forEach((id, i) => {
    const st = document.getElementById(id);
    if (!st) return;
    st.classList.toggle("on", i === key);
    st.classList.toggle("active", i === key);
    st.classList.toggle("past", key > -1 && i < key);
  });
}

setInterval(() => {
  const now = performance.now();
  Object.entries(STARTED_AT).forEach(([id, t0]) => {
    const c = cards[id];
    if (!c || c.card.dataset.finished === "1") return;
    const secs = Math.round((now - t0) / 1000);
    if (secs >= 5) {
      c.meta.textContent = "working… " + secs + "s" +
        (secs > 30 ? " (cold start can take ~90s)" : "");
    }
  });
}, 1000);

function reset() {
  Object.values(cards).forEach(c => {
    c.body.className = "body empty";
    c.body.textContent = "awaiting...";
    c.status.textContent = "idle";
    c.status.className = "status";
    c.meta.textContent = "";
    c.think.style.display = "none";
    c.think.textContent = "";
    c.card.classList.remove("active","skipped","round2","done");
    c.buffer = "";
  });
  document.getElementById("classify").classList.remove("show");
  document.getElementById("footer").style.display = "none";
  document.getElementById("consensus-panel").style.display = "none";
  document.getElementById("vote-detail").innerHTML = "";
  document.getElementById("vote-buttons").innerHTML = "";
  document.getElementById("vote-status").textContent = "";
  setPhase("idle");
  applyCouncilSkin(null);
  window._sessTokens = 0;
  window._sessCalls = 0;
  const fp = document.getElementById("footprint");
  if (fp) fp.textContent = "";
  Object.keys(STARTED_AT).forEach(k => delete STARTED_AT[k]);
  Object.keys(TTFT).forEach(k => delete TTFT[k]);
  Object.values(cards).forEach(c => { c.card.dataset.finished = "0"; });
  // Terminal-outcome bookkeeping must not survive into the next run.
  window._sessionEndSeen = false;
  window._metricStatus = null;
  window._pollErrorCode = null;
  r1Pill.classList.remove("active"); r2Pill.classList.remove("active");
  RAIL.forEach(id => { const st = document.getElementById(id); if (st) st.classList.remove("on", "active", "past"); });
}

function setControlsDisabled(state) {
  ["go", "forceAll", "skipR2", "skipVote", "imgBtn", "bgRun"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = state;
  });
}

// Only the current observation may mutate run-specific UI after awaiting I/O.
// Superseding observation stops polling/rendering, not the durable background job.
let displayGeneration = 0;

async function convene(opts) {
  if (document.getElementById("go").disabled) return;
  const q = document.getElementById("q").value.trim();
  if (!q) return;
  const generation = ++displayGeneration;
  setControlsDisabled(true);
  reset();
  setPhase("classifying");

  const budget = parseInt(document.getElementById("budget").value || "0", 10) || 0;
  const body = {
    question: q,
    force_all: opts.force_all,
    skip_round2: opts.skip_round2,
    skip_vote: opts.skip_vote,
    max_session_tokens: budget,
  };
  if (window._imageDataUrl) body.image_data_url = window._imageDataUrl;

  // A curated council replaces auto-routing, so foreground runs go to their
  // own endpoint. Budget, skip flags and any image travel unchanged.
  const curated = templateSelect.value;
  let endpoint = "/api/council";
  if (curated) {
    endpoint = "/api/council/from-template";
    body.template_id = curated;
  }

  // Background mode: queue via /api/council/async for BOTH auto-routed and
  // curated councils; a curated council travels as body.template_id. Nothing
  // streams, so the request returns immediately and we poll. This is the
  // answer to "why would I sit here for four minutes?".
  if (document.getElementById("bgRun").checked) {
    setPhase("queuing");
    try {
      const resp = await agoraFetch("/api/council/async", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body),
      });
      const start = await resp.json().catch(() => ({}));
      if (generation !== displayGeneration) return;
      if (!resp.ok || !start.session_id) {
        throw new Error(start.error || `Request rejected (${resp.status})`);
      }
      rememberSession(start.session_id);
      document.getElementById("footprint").textContent =
        "queued as " + start.session_id + " — you can close this tab; it keeps running.";
      await pollBackground(start.session_id, generation);
    } catch (err) {
      if (generation !== displayGeneration) return;
      setPhase("background error");
      document.getElementById("footprint").textContent = err.message;
    } finally {
      if (generation === displayGeneration) setControlsDisabled(false);
    }
    return;
  }

  let resp;
  try {
    resp = await agoraFetch(endpoint, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body),
    });
    if (generation !== displayGeneration) return;
    if (!resp.ok) {
      const rejected = await resp.json().catch(() => ({}));
      const detail = Array.isArray(rejected.detail)
        ? rejected.detail.map(item => item.msg).join("; ") : rejected.detail;
      throw new Error(rejected.error || detail || `Request rejected (${resp.status})`);
    }
  } catch (err) {
    if (generation !== displayGeneration) return;
    setPhase("request rejected");
    document.getElementById("footprint").textContent = err.message;
    setControlsDisabled(false);
    return;
  }
  try {
    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    while (true) {
      const {value, done} = await reader.read();
      if (generation !== displayGeneration) {
        if (reader.cancel) await reader.cancel();
        return;
      }
      if (done) break;
      buf += decoder.decode(value, {stream:true});
      const lines = buf.split("\\n");
      buf = lines.pop();
      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        handleEvent(JSON.parse(line.slice(6)));
      }
    }
  } catch (err) {
    if (generation !== displayGeneration) return;
    setPhase("stream interrupted");
    document.getElementById("footprint").textContent = err.message || "stream interrupted";
  } finally {
    if (generation === displayGeneration) setControlsDisabled(false);
  }
  if (generation !== displayGeneration) return;
  // EOF is NOT a terminal outcome. Only a session_end event can say the run
  // finished — and it says WHICH outcome. Without one, never claim "complete".
  let fpText = document.getElementById("footprint").textContent;
  if (window._sessionEndSeen) {
    // The terminal event already wrote an honest status line; extend it with
    // what the deliberation cost, in the units the free tier actually meters.
    try {
      const q = await (await agoraFetch("/api/quota")).json();
      fpText += `   |   today: ${q.total_calls} calls · ${q.total_tokens.toLocaleString()} tokens`;
    } catch (e) { /* the session figure alone is still useful */ }
    if (generation !== displayGeneration) return;
    document.getElementById("footprint").textContent = fpText;
    return;
  }
  setPhase("stream ended — no terminal status");
  document.getElementById("footprint").textContent =
    (fpText ? fpText + " · " : "") + "stream ended without a terminal session status";
}

// Keyboard shortcuts (Phase 8)
document.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
    e.preventDefault();
    document.getElementById('go').click();
  }
  if (e.key >= '1' && e.key <= '6' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    const target = e.target.tagName;
    if (target !== 'INPUT' && target !== 'TEXTAREA') {
      const idx = parseInt(e.key) - 1;
      const allCards = document.querySelectorAll('.card');
      if (allCards[idx]) {
        allCards[idx].scrollIntoView({ behavior: 'smooth', block: 'center' });
        allCards[idx].focus();
      }
    }
  }
  if (e.key === 'v' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    const tgt = e.target.tagName;
    if (tgt !== 'INPUT' && tgt !== 'TEXTAREA') {
      const panel = document.getElementById('voting-panel');
      if (panel) panel.style.display = panel.style.display === 'none' ? 'block' : 'none';
    }
  }
  if (e.key === 'Escape') {
    document.getElementById('classify').classList.remove('show');
    const vp = document.getElementById('voting-panel');
    if (vp) vp.style.display = 'none';
  }
});
// --- Curated council templates (P3) ---
const templateSelect = document.getElementById("template");
window._templateMap = {};
agoraFetch("/api/templates").then(r => r.json()).then(data => {
  const map = {};
  (data.templates || []).forEach(t => {
    map[t.id] = t;
    const opt = document.createElement("option");
    opt.value = t.id;
    opt.textContent = t.name;
    templateSelect.appendChild(opt);
  });
  window._templateMap = map;
}).catch(() => {});
// Re-skin the cards immediately when a council is chosen, so the switch is
// visible before anything runs. Base council is restored for "auto-routed".
function applyCouncilSkin(t) {
  council.forEach(base => {
    const ov = t ? (t.members || []).find(m => m.id === base.id) : null;
    const set = (sel, val) => {
      const el = document.querySelector("#card-" + base.id + " " + sel);
      if (el) el.textContent = val;
    };
    set(".name", (ov && ov.name) || base.name);
    set(".mark", mark((ov && ov.name) || base.name));
    set(".role", (ov && ov.role) || base.role);
  });
}
templateSelect.addEventListener("change", () => {
  const t = window._templateMap[templateSelect.value];
  document.getElementById("template-desc").textContent =
    t ? t.description + " — " + t.members.length + " members" : "";
  applyCouncilSkin(t || null);
});

document.getElementById("go").onclick = () => convene({force_all: false, skip_round2: false, skip_vote: false});
document.getElementById("forceAll").onclick = () => convene({force_all: true, skip_round2: false, skip_vote: false});
document.getElementById("skipR2").onclick = () => convene({force_all: false, skip_round2: true, skip_vote: false});
document.getElementById("skipVote").onclick = () => convene({force_all: false, skip_round2: false, skip_vote: true});

// Image upload
document.getElementById("imgBtn").onclick = () => document.getElementById("img").click();
document.getElementById("img").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  document.getElementById("imgStatus").textContent = "uploading...";
  const b64 = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
  try {
    const resp = await agoraFetch("/api/upload", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({filename: file.name, data_base64: b64, mime: file.type}),
    });
    const data = await resp.json();
    if (data.data_url) {
      window._imageDataUrl = data.data_url;
      document.getElementById("imgPreview").src = data.data_url;
      document.getElementById("kv-image").style.display = "block";
      document.getElementById("imgStatus").textContent = `${file.name} (${Math.round(data.size_bytes/1024)} KB)`;
    } else {
      document.getElementById("imgStatus").textContent = (data.error || "upload failed");
    }
  } catch (err) {
    document.getElementById("imgStatus").textContent = err.message;
  }
};

// Human vote cast
let humanVoteGeneration = 0;
async function castVote(memberId) {
  const sid = window._currentSessionId;
  if (!sid) return;
  const generation = displayGeneration;
  const voteGeneration = ++humanVoteGeneration;
  const ownsDisplay = () => generation === displayGeneration &&
    sid === window._currentSessionId && voteGeneration === humanVoteGeneration;
  const reason = document.getElementById("vote-reason").value.trim();
  document.getElementById("vote-status").textContent = "submitting...";
  try {
    const resp = await agoraFetch(`/api/sessions/${encodeURIComponent(sid)}/vote`, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({voted_for_id: memberId, reason: reason}),
    });
    const data = await resp.json();
    if (!ownsDisplay()) return;
    if (!resp.ok || !data.ok) {
      document.getElementById("vote-status").textContent = data.error ||
        (typeof data.detail === "string" ? data.detail : "vote rejected");
      return;
    }
    const tallyResp = await agoraFetch(`/api/sessions/${encodeURIComponent(sid)}/votes`);
    const tallyData = await tallyResp.json();
    if (!ownsDisplay()) return;
    if (!tallyResp.ok) throw new Error("vote saved; tally refresh unavailable");
    handleEvent(Object.assign({type: "voting_tally"}, tallyData));
  } catch (err) {
    if (ownsDisplay()) document.getElementById("vote-status").textContent = err.message;
  }
}

// --- Background runs: queue, poll, then rebuild the panels from storage ---
// A background run finishes long after any stream would have; the results come
// back as one JSON snapshot, so they are replayed through the SAME handlers the
// live stream uses (dispatched as synthetic events) rather than re-rendered by
// a second code path that would drift.
const POLL_INTERVAL_MS = 4000;
const POLL_MAX_HTTP_FAILURES = 3;
const TERMINAL_STATUSES = ["completed", "partial", "failed", "cancelled",
                           "interrupted", "legacy_unverified"];

// The session id is not a capability: put ONLY the id in the URL so a
// background run can be reopened later, and keep the link visible even when
// the run fails — the stored session is still inspectable.
function rememberSession(sid) {
  window._currentSessionId = sid;
  try { history.replaceState(null, "", "?session=" + encodeURIComponent(sid)); }
  catch (e) { /* file:// or old browsers: polling still works */ }
  document.getElementById("footer").style.display = "flex";
  document.getElementById("session-id").textContent = "session: " + sid;
  document.getElementById("export-link").href = "/api/sessions/" + sid + "/export.md";
  document.getElementById("session-link").href = "/api/sessions/" + sid;
}

function pollBackground(sid, generation = ++displayGeneration) {
  return new Promise(resolve => {
    let httpFailures = 0;
    const tick = async () => {
      if (generation !== displayGeneration) return resolve();
      let resp = null;
      let s = null;
      try {
        resp = await agoraFetch("/api/council/async/" + sid);
        s = await resp.json().catch(() => ({}));
      } catch (e) { s = null; }
      if (generation !== displayGeneration) return resolve();
      // Status-aware HTTP handling: a network/HTTP failure is retried a
      // bounded number of times, then we stop — never poll forever.
      if (!resp || !resp.ok || !s || !s.status) {
        httpFailures += 1;
        if (httpFailures >= POLL_MAX_HTTP_FAILURES) {
          setPhase("background poll failed");
          document.getElementById("footprint").textContent =
            (s && (s.error || s.detail)) ||
            "polling failed (HTTP " + (resp ? resp.status : "network error") + ")";
          return resolve();
        }
        setPhase("background poll retrying (" + httpFailures + "/" + POLL_MAX_HTTP_FAILURES + ")");
        setTimeout(tick, POLL_INTERVAL_MS);
        return;
      }
      httpFailures = 0;
      const status = s.status;
      if (status === "queued" || status === "running") {
        const secs = s.started_at ? Math.max(0, Math.round(Date.now() / 1000 - s.started_at)) : 0;
        setPhase("background · " + status + (s.queue_position ? " · position " + s.queue_position : "") + (secs ? " " + secs + "s" : ""));
        setTimeout(tick, POLL_INTERVAL_MS);
        return;
      }
      if (TERMINAL_STATUSES.indexOf(status) === -1) {
        // Unknown status: surface it and STOP rather than poll forever.
        setPhase("unknown background status: " + status);
        document.getElementById("footprint").textContent =
          "poll returned unrecognized status '" + status + "'; stopped polling.";
        return resolve();
      }
      // Terminal outcome from the authoritative poll endpoint. Render stored
      // results honestly for every terminal status — partial results still
      // export and replay; failure keeps the session link.
      try {
        await loadFinishedSession(sid, status, generation, s);
      } catch (e) {
        if (generation !== displayGeneration) return resolve();
        setPhase(status + " (background)");
        document.getElementById("footprint").textContent =
          status + (s.error_code ? " · " + s.error_code : "") +
          " · results unavailable: " + ((e && e.message) || e);
      }
      return resolve();
    };
    tick();
  });
}

async function loadFinishedSession(sid, pollStatus, generation = displayGeneration, pollOutcome = null) {
  if (generation !== displayGeneration) return;
  setPhase("loading results");
  let session = null;
  try {
    const resp = await agoraFetch("/api/sessions/" + sid);
    const data = await resp.json().catch(() => ({}));
    if (resp.ok && data && !data.error) session = data;
  } catch (e) { session = null; }
  if (generation !== displayGeneration) return;
  if (!session) {
    setPhase((pollStatus || "session") + " — results unavailable");
    return;
  }
  let votes = null;
  try { votes = await (await agoraFetch("/api/sessions/" + sid + "/votes")).json(); } catch (e) { /* optional */ }
  if (generation !== displayGeneration) return;
  renderSession(session, votes, pollStatus, pollOutcome);
}

function usageCaveat(usage) {
  let label = "";
  if (usage.estimated_calls) label += " · " + usage.estimated_calls + " estimated calls";
  if (usage.unknown_calls) label += " · " + usage.unknown_calls + " unknown usage calls";
  return label;
}

function renderSession(session, votes, pollStatus, pollOutcome = null) {
  // Bookkeeping belongs to this snapshot, not whichever observer last set a global.
  const pollError = pollOutcome && pollOutcome.error_code;
  const pollMetric = (pollOutcome && pollOutcome.metric_status) || "unavailable";
  reset();
  // Only an explicit "completed" status reads as a complete run. Legacy rows
  // carry no status; trust the poll outcome that led us here, and label
  // anything else honestly.
  const status = session.status || pollStatus || "legacy_unverified";
  const names = {};
  (session.responses || []).forEach(r => { names[r.member_id] = r.member_name; });
  window._councilNames = Object.assign({}, window._councilNames, names);

  (session.responses || []).forEach(r => {
    if (r.tokens != null) window._sessTokens += r.tokens;
    window._sessCalls += 1;
    const c = cards[r.member_id];
    if (!c) return;
    const rStatus = r.status || "completed";
    const honest = rStatus !== "completed";
    c.status.textContent = honest ? rStatus : "done";
    c.status.className = honest ? "status skip" : "status done";
    c.card.dataset.finished = "1";
    c.card.classList.add("done");
    if (r.round === 2) c.card.classList.add("round2");
    c.body.className = "body";
    if (r.answer_kind === "no_visible_answer" || (!r.text && honest)) {
      c.body.textContent = "(no visible answer" +
        (r.error_code ? " · " + r.error_code : "") + ")";
    } else {
      try { c.body.innerHTML = DOMPurify.sanitize(marked.parse(r.text || "")); }
      catch (e) { c.body.textContent = r.text || ""; }
    }
    // tokens/elapsed may be null on failed/cancelled/inflight rows: label the
    // absence instead of presenting a fabricated zero as observed usage.
    const elapsedTxt = r.elapsed != null ? r.elapsed.toFixed(1) + "s" : "elapsed unknown";
    const tokensTxt = r.tokens != null ? r.tokens + " tokens" : "tokens unknown";
    c.meta.textContent = "R" + r.round + " · " + elapsedTxt + " · " + tokensTxt;
  });

  rememberSession(session.id);

  if (votes && (votes.n_voters || votes.ballot_version === 1 || votes.ballot_status === "unverified")) {
    document.getElementById("voting-panel").style.display = "block";
    handleEvent(Object.assign({type: "voting_tally"}, votes));
  }
  if (session.agreement_before != null) {
    handleEvent({type: "consensus",
                 agreement_before: session.agreement_before,
                 agreement_after: session.agreement_after,
                 fault_line: session.fault_line});
  }
  const complete = status === "completed";
  setPhase(complete ? "complete (background)" : status + " (background)");
  // Never present a missing total/elapsed as an observed zero.
  let tokensLabel = "tokens unknown";
  if (session.total_tokens != null) tokensLabel = session.total_tokens.toLocaleString() + " tokens";
  else if (window._sessTokens > 0) tokensLabel = window._sessTokens.toLocaleString() + " tokens (response sum)";
  const hasLedger = session.usage && session.usage.calls > 0;
  if (hasLedger) {
    window._sessCalls = session.usage.calls;
    window._sessTokens = session.usage.total_tokens;
  }
  const elapsedLabel = session.elapsed_total != null ? " · " + session.elapsed_total.toFixed(0) + "s" : " · elapsed unknown";
  const callsLabel = hasLedger ? window._sessCalls + " calls" : "calls unavailable (legacy/unrecorded)";
  let fp = "background run · " + callsLabel + " · " + tokensLabel + elapsedLabel;
  if (session.usage) fp += usageCaveat(session.usage);
  if (!complete) fp += " · " + status;
  const errorCode = session.error_code || pollError;
  if (errorCode) fp += " · " + errorCode;
  const metric = session.metric_status || pollMetric;
  if (metric && metric !== "available" && metric !== "pending") {
    fp += " · convergence metric " + metric;
  }
  document.getElementById("footprint").textContent = fp;
}

function handleEvent(evt) {
  if (evt.type === "classify") {
    document.getElementById("classify").classList.add("show");
    if (evt.names) window._councilNames = evt.names;
    if (evt.members) {
      Object.entries(evt.members).forEach(([id, m]) => {
        const set = (sel, val) => {
          const el = document.querySelector("#card-" + id + " " + sel);
          if (el) el.textContent = val;
        };
        set(".name", m.name);
        set(".mark", mark(m.name));
        set(".role", m.role);
      });
    }
    setPhase("round 1");
    document.getElementById("kv-intent").textContent = evt.intent;
    const routeEl = document.getElementById("kv-route");
    routeEl.innerHTML = "";
    evt.route.forEach(r => {
      const pill = document.createElement("span");
      pill.className = "badge on";
      pill.textContent = r;
      routeEl.appendChild(pill);
    });
    Object.keys(cards).forEach(id => {
      if (id === "herald") return;
      if (!evt.route.includes(id)) {
        cards[id].card.classList.add("skipped");
        cards[id].status.textContent = "skipped";
        cards[id].status.className = "status skip";
        cards[id].body.textContent = "(not routed)";
      }
    });
    r1Pill.classList.add("active");
    return;
  }
  if (evt.type === "round") {
    if (evt.round === 2) r2Pill.classList.add("active");
    setPhase("round 2 — follow-up");
    return;
  }
  if (evt.type === "voting_start") {
    setPhase("voting");
    document.getElementById("voting-panel").style.display = "block";
    document.getElementById("vote-tally").textContent = "Members are voting...";
    return;
  }
  if (evt.type === "vote_invalid" || evt.type === "vote_error") {
    document.getElementById("voting-panel").style.display = "block";
    const div = document.createElement("div");
    div.style.color = "var(--warn)";
    const label = evt.type === "vote_invalid" ? "Invalid ballot — not counted" : "Vote unavailable — not counted";
    div.textContent = `${nameOf(evt.voter)}: ${label}`;
    document.getElementById("vote-detail").appendChild(div);
    return;
  }
  if (evt.type === "vote_done") {
    const detail = document.getElementById("vote-detail");
    const div = document.createElement("div");
    const ranked = (evt.ranking && evt.ranking.length ? evt.ranking : [evt.voted_for])
      .map((id, i) => `${i + 1}. ${esc(nameOf(id))}`).join("  ");
    div.textContent = `${nameOf(evt.voter)} ranked: ${ranked} — "${evt.reason}"`;
    detail.appendChild(div);
    return;
  }
  if (evt.type === "voting_tally") {
    window._councilNames = Object.assign({}, window._councilNames, evt.names || {});
    const eligible = [...new Set(evt.eligible_candidate_ids || [])]
      .filter(id => council.some(m => m.id === id));
    const plural = evt.plurality || {};
    let html = "";
    if (evt.ballot_status === "unverified") {
      html += "<div>Historical ballot eligibility is unverified; no certified tally or voting controls.</div>";
    } else if (!eligible.length && !evt.n_voters) {
      html += "<div>No eligible answers — no peer consensus or human vote.</div>";
    } else if (!evt.n_voters) {
      html += "<div>No valid peer ballots — no winner.</div>";
    } else if (evt.leader) {
      html += `<div style="margin-bottom:12px">Most endorsed: <strong>${esc(nameOf(evt.leader))}</strong>`
            + ` — ${plural[evt.leader]} of ${evt.n_voters} first-choice nominations</div>`;
    } else {
      const spread = Object.values(plural).join("–");
      html += `<div style="margin-bottom:12px;color:var(--warn)"><strong>No clear consensus</strong> — first-choice`
            + ` nominations split ${spread} across ${Object.keys(plural).length} members.`
            + ` The council did not converge on one best answer.</div>`;
    }
    html += `<table><tr><th>Voter</th><th>Ranked, best first</th></tr>`;
    Object.entries(evt.matrix || {}).forEach(([voter, ranked]) => {
      html += `<tr><td style="white-space:nowrap">${esc(nameOf(voter))}</td><td>`
            + ranked.map((id, i) => `<span class="badge${i === 0 ? " on" : ""}">${i + 1}. ${esc(nameOf(id))}</span>`).join(" ")
            + `</td></tr>`;
    });
    html += `</table>`;
    const borda = Object.entries(evt.borda || {}).sort((a, b) => b[1] - a[1]);
    if (borda.length) {
      html += `<div class="caveat">Rank-aggregate points: `
            + borda.map(([id, p]) => `${esc(nameOf(id))} ${p}`).join(" · ")
            + ` — self-nominations excluded</div>`;
    }
    if ((evt.unavailable_voter_ids || []).length) {
      html += `<div class="caveat">No counted peer ballot: `
            + evt.unavailable_voter_ids.map(id => esc(nameOf(id))).join(", ") + `</div>`;
    }
    document.getElementById("vote-tally").innerHTML = html;
    // Populate human vote buttons
    const btnContainer = document.getElementById("vote-buttons");
    btnContainer.innerHTML = "";
    eligible.forEach(id => {
      const btn = document.createElement("button");
      btn.className = "alt";
      btn.style.padding = "4px 10px";
      btn.style.fontSize = "12px";
      btn.dataset.memberId = id;
      btn.textContent = nameOf(id);
      btn.onclick = () => castVote(id);
      btnContainer.appendChild(btn);
    });
    const human = evt.human_vote;
    document.getElementById("vote-status").textContent = human
      ? `Your vote: ${nameOf(human.voted_for_id)} — separate from peer consensus` : "";
    return;
  }
  if (evt.type === "skip" && evt.phase === "vote") {
    const detail = document.getElementById("vote-detail");
    detail.innerHTML += `<div style="color:var(--warn)">${evt.member} skipped (budget)</div>`;
    return;
  }
  if (evt.type === "skip" && cards[evt.member]) {
    const c = cards[evt.member];
    c.status.textContent = "skipped";
    c.status.className = "status skip";
    c.card.dataset.finished = "1";
    c.card.classList.remove("active");
    c.card.classList.add("done");
    // A skipped R2 must not erase the visible R1 answer.
    if (!c.buffer) c.body.textContent = "(skipped · " + (evt.reason || "not_requested") + ")";
    c.meta.textContent = "R" + (evt.round || 1) + " · elapsed unknown · tokens unknown";
    return;
  }
  if (evt.type === "consensus") {
    const panel = document.getElementById("consensus-panel");
    panel.style.display = "block";
    const b = evt.agreement_before, a = evt.agreement_after, d = a - b;
    const arrow = d > 0 ? "↑" : (d < 0 ? "↓" : "→");
    // The absolute 0-100 scale is a single judge's estimate and is NOT calibrated
    // across judges; the direction of travel is the defensible part.
    const dirCls = d > 0 ? "dir-up" : (d < 0 ? "dir-down" : "dir-flat");
    const verdict = d >= 10 ? "converged" : (d <= -10 ? "diverged" : "little movement");
    document.getElementById("consensus-body").innerHTML =
      `<div style="display:flex;align-items:center;flex-wrap:wrap">`
      + `<span class="verdict-num">${b}</span>`
      + `<span class="verdict-arrow">${arrow}</span>`
      + `<span class="verdict-num ${dirCls}">${a}</span>`
      + `<span class="badge ${dirCls}" style="margin-left:14px">${verdict}</span>`
      + `<span class="num" style="margin-left:12px">${d > 0 ? "+" : ""}${d} points</span>`
      + `</div>`
      + `<div style="margin-top:14px"><span class="k">Main fault line</span><div style="margin-top:4px">${esc(evt.fault_line)}</div></div>`
      + `<div class="caveat">Scored by a neutral judge (the router model, which never answers) reading both rounds. The DIRECTION of movement is the signal; the absolute 0-100 scale is one judge's estimate and is not calibrated across models.</div>`;
    return;
  }
  if (evt.type === "budget_exceeded") {
    const detail = document.getElementById("vote-detail") || document.getElementById("voting-panel");
    detail.innerHTML += `<div style="color:var(--warn);margin-top:8px">Soft threshold reached: ${evt.tokens_used}/${evt.limit} recorded tokens; in-flight calls may overshoot</div>`;
    return;
  }
  if (evt.type === "queued") {
    rememberSession(evt.session_id);
    setPhase("queued · position " + evt.queue_position);
    return;
  }
  if (evt.type === "session") {
    rememberSession(evt.session_id);
    return;
  }
  if (evt.type === "session_end") {
    // The ONE authoritative terminal event for a foreground stream: only this
    // (never EOF) may set a terminal status, and it says WHICH outcome.
    window._sessionEndSeen = true;
    if (evt.session_id) rememberSession(evt.session_id);
    if (evt.metric_status) window._metricStatus = evt.metric_status;
    const st = evt.status || "unknown";
    setPhase(st === "completed" ? "complete" : st);
    let fp = "session " + st;
    if (evt.usage) {
      window._sessTokens = evt.usage.total_tokens;
      window._sessCalls = evt.usage.calls;
      fp += " · " + evt.usage.calls + " calls" + usageCaveat(evt.usage);
    }
    if (evt.total_tokens != null) fp += " · " + evt.total_tokens.toLocaleString() + " tokens";
    else fp += " · tokens unknown";
    if (evt.elapsed != null) fp += " · " + evt.elapsed.toFixed(1) + "s";
    else fp += " · elapsed unknown";
    if (evt.error_code) fp += " · " + evt.error_code;
    if (evt.metric_status && evt.metric_status !== "available") {
      fp += " · convergence metric " + evt.metric_status;
    }
    document.getElementById("footprint").textContent = fp;
    return;
  }
  if (evt.type === "metric_unavailable") {
    // Label the absence of the convergence metric; never imply it was measured.
    window._metricStatus = evt.metric_status || "unavailable";
    const panel = document.getElementById("consensus-body");
    if (panel && panel.parentElement && panel.parentElement.style.display !== "none") {
      panel.innerHTML += `<div class="caveat">Convergence metric ${esc(window._metricStatus)} for this session.</div>`;
    }
    return;
  }
  if (evt.type === "member_end") {
    // Non-success member end: render the honest outcome, never a bare "done".
    const cme = cards[evt.member];
    if (!cme) return;
    const mst = evt.status || "failed";
    cme.status.textContent = mst;
    cme.status.className = "status skip";
    cme.card.dataset.finished = "1";
    cme.card.classList.remove("active");
    cme.body.className = "body";
    const mtext = evt.text || "";
    if (evt.answer_kind === "no_visible_answer" || !mtext) {
      cme.body.textContent = "(no visible answer" +
        (evt.error_code ? " · " + evt.error_code : "") + ")";
    } else {
      try { cme.body.innerHTML = DOMPurify.sanitize(marked.parse(mtext)); }
      catch (e) { cme.body.textContent = mtext; }
    }
    const mElapsed = evt.elapsed != null ? evt.elapsed.toFixed(1) + "s" : "elapsed unknown";
    const mTokens = evt.tokens != null ? evt.tokens + " tokens" : "tokens unknown";
    cme.meta.textContent = "R" + (evt.round || 1) + " · " + mst + " · " +
      mElapsed + " · " + mTokens + (evt.error_code ? " · " + evt.error_code : "");
    if (evt.tokens != null) window._sessTokens = (window._sessTokens || 0) + evt.tokens;
    return;
  }
  if (evt.type === "waiting") {
    // The backend has always emitted this; the client silently dropped it, so a
    // rate-limited retry was indistinguishable from a hang.
    const cw = cards[evt.member];
    if (cw) {
      cw.status.textContent = evt.reason === "rate_limited"
        ? "rate-limited · retry " + evt.retry_in + "s"
        : "retrying in " + evt.retry_in + "s";
      cw.status.className = "status skip";
    }
    setPhase(evt.reason === "rate_limited" ? "rate limited — retrying" : "retrying");
    return;
  }
  const c = cards[evt.member];
  if (!c) return;
  if (evt.type === "start") {
    c.status.textContent = evt.round === 2 ? "round 2..." : "speaking...";
    c.status.className = evt.round === 2 ? "status live-r2" : "status live";
    c.body.className = "body";
    c.body.textContent = "";
    c.buffer = "";
    c.card.classList.add("active");
    if (evt.round === 2) c.card.classList.add("round2");
    STARTED_AT[evt.member] = performance.now();
    c.card.dataset.finished = "0";
    delete TTFT[evt.member];
    c.meta.textContent = "waiting for first token…";
    setPhase(evt.member === "arbiter"
      ? "synthesis" + (evt.round === 2 ? " · final verdict" : " · round 1")
      : (evt.round === 2 ? "round 2" : "round 1"));
  } else if (evt.type === "delta") {
    if (STARTED_AT[evt.member] != null && TTFT[evt.member] == null) {
      TTFT[evt.member] = Math.round(performance.now() - STARTED_AT[evt.member]);
    }
    // Accumulate raw markdown and re-render (Phase 6: streaming markdown)
    c.buffer = (c.buffer || "") + evt.text;
    try {
      c.body.innerHTML = DOMPurify.sanitize(marked.parse(c.buffer));
    } catch (e) {
      c.body.textContent = c.buffer;
    }
  } else if (evt.type === "thinking") {
    c.think.style.display = "block";
    c.think.textContent += evt.text;
  } else if (evt.type === "done") {
    const dStatus = evt.status && evt.status !== "completed" ? evt.status : "done";
    c.status.textContent = dStatus;
    c.status.className = evt.status && evt.status !== "completed" ? "status skip" : "status done";
    c.card.dataset.finished = "1";
    c.card.classList.add("done");
    if (evt.tokens != null) window._sessTokens = (window._sessTokens || 0) + evt.tokens;
    window._sessCalls = (window._sessCalls || 0) + 1;
    const ttft = TTFT[evt.member] != null ? ` · ${TTFT[evt.member]}ms TTFT` : "";
    // tokens/elapsed may be null: label the absence, never fabricate zeros.
    const dElapsed = evt.elapsed != null ? evt.elapsed.toFixed(1) + "s" : "elapsed unknown";
    const dTokens = evt.tokens != null ? evt.tokens + " tokens" : "tokens unknown";
    c.meta.textContent = `R${evt.round} · ${dElapsed} · ${dTokens}${ttft}`;
    c.card.classList.remove("active");
  } else if (evt.type === "error") {
    c.body.textContent = evt.error;
    c.status.textContent = "error";
  }
}

// A background run can be reopened from ?session=<id> alone: the id is not a
// capability, so it is safe to keep in the URL and reload. Poll, never re-queue.
(function reopenBackgroundFromUrl() {
  const sid = new URLSearchParams(location.search).get("session");
  if (!sid) return;
  rememberSession(sid);
  setControlsDisabled(true);
  setPhase("loading session " + sid);
  const generation = ++displayGeneration;
  window._reopenPromise = pollBackground(sid, generation).finally(() => {
    if (generation === displayGeneration) setControlsDisabled(false);
  });
})();
</script>
</body>
</html>
"""

# --- Session list & stats HTML pages ---

PAGE_CSS = """:root {
  --void:#08090a; --s1:#0f1011; --s2:#161718; --s3:#1c1d20;
  --line:#23252a; --line-2:#303338;
  --text:#f7f8f8; --text-body:#d4d7dc; --text-2:#8a8f98; --text-3:#5c6169;
  --accent:#6470e8; --accent-2:#8f97f2; --accent-bg:rgba(100,112,232,.12);
  --mono: ui-monospace, "SF Mono", SFMono-Regular, Menlo, monospace;
  --sans: Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif;
}
* { box-sizing: border-box; }
body {
  margin: 0 auto; max-width: 1180px; padding: 40px 32px 64px;
  background: var(--void); color: var(--text-body);
  font-family: var(--sans); font-size: 14px; line-height: 1.55;
  font-feature-settings: "cv01", "ss03"; -webkit-font-smoothing: antialiased;
}
h1 { font-size: 19px; font-weight: 560; letter-spacing: -0.021em; color: var(--text); margin: 0; }
h3 { font-size: 13px; font-weight: 560; color: var(--text); margin: 28px 0 10px; letter-spacing: -0.006em; }
.eyebrow { font-family: var(--mono); font-size: 10.5px; font-weight: 500; letter-spacing: .08em;
  text-transform: uppercase; color: var(--text-3); }
a { color: var(--accent-2); text-decoration: none; } a:hover { color: var(--text); }
.masthead { display: flex; align-items: baseline; justify-content: space-between; gap: 24px; margin-bottom: 22px; }
table { border-collapse: collapse; width: 100%; }
th { text-align: left; padding: 0 12px 8px 0; border-bottom: 1px solid var(--line);
  font-family: var(--mono); font-size: 10.5px; font-weight: 500; letter-spacing: .08em;
  text-transform: uppercase; color: var(--text-3); }
td { padding: 8px 12px 8px 0; border-bottom: 1px solid var(--line); font-size: 13px; color: var(--text-body); }
tr:last-child td { border-bottom: 0; }
td.num, .num { font-family: var(--mono); font-size: 12px; color: var(--text-2); font-variant-numeric: tabular-nums; }
td.q { max-width: 520px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
/* KPI row: hairline dividers from a 1px grid gap, no nested cards. */
.kpi { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 1px;
  background: var(--line); border: 1px solid var(--line); border-radius: 10px; overflow: hidden; }
.kpi .box { background: var(--s1); padding: 15px 16px; }
.kpi .n { font-family: var(--mono); font-size: 26px; font-weight: 500; letter-spacing: -0.02em;
  color: var(--text); font-variant-numeric: tabular-nums; }
.kpi .l { font-family: var(--mono); font-size: 10.5px; letter-spacing: .08em; text-transform: uppercase;
  color: var(--text-3); margin-top: 5px; }
.note { font-size: 12px; color: var(--text-3); margin-top: 16px; max-width: 72ch; line-height: 1.6; }"""

def _page(title, eyebrow, heading, body):
    """Secondary pages share PAGE_CSS so their palettes cannot drift apart.
    Each page previously carried its own copy, which is how one of them kept a
    one-off accent colour after the redesign."""
    return (
        '<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>' + title
        + '</title>\n<style>\n' + PAGE_CSS + '\n</style></head>\n<body>\n'
        + '<div class="masthead">\n  <div><div class="eyebrow">' + eyebrow
        + '</div><h1>' + heading + '</h1></div>\n  <a href="/">Back to council</a>\n</div>\n'
        + body + '\n</body></html>'
    )


SESSIONS_HTML = _page(
    "Agora — Sessions", "Archive", "Past sessions",
    '<table>\n'
    '  <tr><th>Session</th><th>Question</th><th>Intent</th><th>State</th><th>Tokens</th>'
    '<th>Elapsed</th><th>Created</th></tr>\n'
    '{rows}\n'
    '</table>',
)

STATS_HTML = _page(
    "Agora — Stats", "Ledger", "Council statistics",
    '<div class="kpi">\n'
    '  <div class="box"><div class="n">{total_sessions}</div><div class="l">Sessions</div></div>\n'
    '  <div class="box"><div class="n">{total_responses}</div><div class="l">Member responses</div></div>\n'
    '  <div class="box"><div class="n">{unique_members}</div><div class="l">Active members</div></div>\n'
    '  <div class="box"><div class="n">{estimated_responses}</div><div class="l">Pre-fix token rows</div></div>\n'
    '</div>\n'
    '<h3>By member</h3>\n'
    '<table>\n'
    '  <tr><th>Member</th><th>Calls</th><th>Tokens</th><th>Reasoning chunks</th><th>Avg latency</th></tr>\n'
    '  {member_rows}\n'
    '</table>\n'
    '<h3>Today — per model</h3>\n'
    '<table>\n'
    '  <tr><th>Model</th><th>Calls</th><th>Tokens</th></tr>\n'
    '  {today_rows}\n'
    '</table>\n'
    '<p class="note">Recorded token subtotal; estimates and unknown usage are labeled in session JSON. The free tier allows one concurrent request '
    'and resets every 5h / 7d; a single deliberation is 8+ calls.</p>',
)
