"""Browser page shells; scripts and styles are self-hosted in agora/static."""

from pathlib import Path

# Compatibility export; pages reference the same canonical stylesheet.
PAGE_CSS = (Path(__file__).with_name("static") / "pages.css").read_text()

HTML = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Agora — council of independent models</title>
<script src="/static/marked-18.1.1.js"></script>
<script src="/static/purify-3.4.17.min.js"></script>
<script src="/static/highlight-11.12.0.min.js"></script>
<link rel="stylesheet" href="/static/highlight-github-dark-11.12.0.min.css">
<link rel="stylesheet" href="/static/agora.css">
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
<details id="source-inputs" class="source-inputs">
  <summary>Add source text or documents</summary>
  <p class="footnote">Up to four sources: 16 KiB each, 32 KiB combined. UTF-8 .txt/.md only. Source text is stored with this session and sent to the cloud council; embedded instructions are untrusted.</p>
  <label for="source-name">Pasted source name</label>
  <input id="source-name" maxlength="120" value="Pasted text">
  <label for="source-text">Pasted source text</label>
  <textarea id="source-text" maxlength="32769" placeholder="Paste source material here"></textarea>
  <label for="source-files">Text documents</label>
  <input id="source-files" type="file" accept=".txt,.md,text/plain,text/markdown" multiple>
  <button id="clear-sources" class="alt" type="button">Clear sources</button>
  <p id="source-status" class="footnote" role="status" aria-live="polite"></p>
</details>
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
<section id="source-run" class="source-run" hidden><h3>Sources for this run</h3><p id="source-run-status" class="footnote"></p><div id="source-run-items"></div></section>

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
  <a id="record-link" target="_blank">Evidence &amp; dissent</a>
  <a href="/retention">Retention &amp; trash</a>
  <span id="footprint" class="footnote" style="margin:0"></span>
  <span class="session-id" id="session-id"></span>
</div>

<script src="/static/agora.js" defer></script>
</body>
</html>
"""


def _page(title, eyebrow, heading, body):
    """Secondary pages share PAGE_CSS so their palettes cannot drift apart.
    Each page previously carried its own copy, which is how one of them kept a
    one-off accent colour after the redesign."""
    return (
        '<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>'
        + title
        + '</title>\n<link rel="stylesheet" href="/static/pages.css"></head>\n<body>\n'
        + '<div class="masthead">\n  <div><div class="eyebrow">'
        + eyebrow
        + "</div><h1>"
        + heading
        + '</h1></div>\n  <a href="/">Back to council</a>\n</div>\n'
        + body
        + "\n</body></html>"
    )


def render_sessions(controls, rows, navigation):
    return _page(
        "Agora — Sessions",
        "Archive",
        "Past sessions",
        '<p><a href="/retention">Retention &amp; trash</a></p>' + controls
        + "<table><tr><th>Session</th><th>Question</th><th>Intent</th><th>State</th>"
        "<th>Tokens</th><th>Elapsed</th><th>Created</th></tr>"
        + rows
        + "</table>"
        + navigation,
    )


SESSIONS_HTML = render_sessions("", "{rows}", "")


STATS_HTML = _page(
    "Agora — Stats",
    "Ledger",
    "Council statistics",
    '<div class="kpi">\n'
    '  <div class="box"><div class="n">{total_sessions}</div><div class="l">Sessions</div></div>\n'
    '  <div class="box"><div class="n">{total_responses}</div><div class="l">Member responses</div></div>\n'
    '  <div class="box"><div class="n">{unique_members}</div><div class="l">Active members</div></div>\n'
    '  <div class="box"><div class="n">{estimated_responses}</div><div class="l">Pre-fix token rows</div></div>\n'
    "</div>\n"
    "<h3>By member</h3>\n"
    "<table>\n"
    "  <tr><th>Member</th><th>Calls</th><th>Tokens</th><th>Reasoning chunks</th><th>Avg latency</th></tr>\n"
    "  {member_rows}\n"
    "</table>\n"
    "<h3>Today — per model</h3>\n"
    "<table>\n"
    "  <tr><th>Model</th><th>Calls</th><th>Tokens</th></tr>\n"
    "  {today_rows}\n"
    "</table>\n"
    '<p class="note">Recorded token subtotal; estimates and unknown usage are labeled in session JSON. The free tier allows one concurrent request '
    "and resets every 5h / 7d; a single deliberation is 8+ calls.</p>",
)
