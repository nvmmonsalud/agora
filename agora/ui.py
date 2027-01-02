"""Browser page shells; scripts and styles are self-hosted in agora/static."""

from pathlib import Path

# Compatibility export; pages reference the same canonical stylesheet.
PAGE_CSS = (Path(__file__).with_name("static") / "pages.css").read_text()

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Agora — council of independent models</title>
<script src="/static/marked-18.1.1.js"></script>
<script src="/static/purify-3.5.1.min.js"></script>
<script src="/static/highlight-11.12.0.min.js"></script>
<link rel="stylesheet" href="/static/highlight-github-dark-11.12.0.min.css">
<link rel="stylesheet" href="/static/agora.css">
</head>
<body class="council-page">
<header class="masthead">
  <div class="brand-block">
    <div class="eyebrow">Council of independent models</div>
    <h1>Agora</h1>
    <p class="lede">Ask a question. Independent models examine it, then Agora brings their findings together.</p>
  </div>
  <nav class="primary-nav" aria-label="Main navigation">
    <a href="/sessions">Sessions</a>
    <a href="/stats">Stats</a>
    <a href="/retention">Retention</a>
  </nav>
</header>

<main>
  <section class="composer" aria-labelledby="question-label">
    <label class="field-label" id="question-label" for="q">Your question</label>
    <textarea id="q" maxlength="10000" rows="3">Should AGI be regulated by a global body, and if so, how?</textarea>
    <details id="source-inputs" class="source-inputs">
      <summary>Add source text or documents</summary>
      <p class="footnote">Up to four sources: 16 KiB each, 32 KiB combined. Text sources are UTF-8 .txt/.md. PDFs are limited to 16 KiB and must be previewed and confirmed; only extracted text is kept for this run. Source text is stored with this session and sent to the cloud council; embedded instructions are untrusted.</p>
      <label for="source-name">Pasted source name</label>
      <input id="source-name" maxlength="120" value="Pasted text">
      <label for="source-text">Pasted source text</label>
      <textarea id="source-text" maxlength="32769" placeholder="Paste source material here"></textarea>
      <label for="source-files">Text documents</label>
      <input id="source-files" type="file" accept=".txt,.md,text/plain,text/markdown" multiple>
      <label for="pdf-source-file">PDF document</label>
      <input id="pdf-source-file" type="file" accept=".pdf,application/pdf">
      <button id="pdf-preview-button" class="button-secondary" type="button">Preview PDF</button>
      <section id="pdf-preview" class="pdf-preview" aria-labelledby="pdf-preview-heading" hidden>
        <h3 id="pdf-preview-heading">Review extracted text</h3>
        <p id="pdf-preview-summary" class="footnote"></p>
        <p id="pdf-preview-claim" class="footnote">This is the text stored in the PDF, as two independent readers both read it. A PDF can display one thing and store another, so it is not a guarantee of what the page shows. Check it against the document before you use it.</p>
        <textarea id="pdf-preview-text" rows="12" readonly aria-label="Extracted PDF text preview" aria-describedby="pdf-preview-claim"></textarea>
        <div class="controls">
          <button id="pdf-confirm-button" class="button-primary" type="button">Use extracted text</button>
          <button id="pdf-cancel-button" class="button-secondary" type="button">Discard preview</button>
        </div>
      </section>
      <button id="clear-sources" class="button-secondary" type="button">Clear sources</button>
      <p id="source-status" class="footnote" role="status" aria-live="polite"></p>
    </details>
    <div class="controls" aria-label="Run settings">
      <div class="control-field budget-field">
        <label class="field-label" for="budget">Soft token threshold</label>
        <input type="number" id="budget" min="0" step="500" placeholder="0 = off" title="In-flight calls may overshoot; unknown usage is not a hard billing cap">
      </div>
      <div class="control-field template-field">
        <label class="field-label" for="template">Council</label>
        <select id="template" title="Curated council">
          <option value="">Auto-routed</option>
        </select>
      </div>
      <label id="bgLabel" class="check" title="Queue the deliberation and close the tab. Useful when you do not need to watch it live.">
        <input type="checkbox" id="bgRun"> Run in background
      </label>
      <button id="imgBtn" class="button-secondary" type="button">Add image</button>
      <input type="file" id="img" accept="image/png,image/jpeg,image/webp" hidden>
      <span id="imgStatus" class="footnote img-status" style="margin:0"></span>
      <button id="go" class="button-primary" type="button">Run analysis</button>
    </div>
    <details id="run-options" class="run-options">
      <summary>Run options</summary>
      <div class="option-list">
        <label class="check"><input type="checkbox" id="forceAll"> Include all council members</label>
        <label class="check"><input type="checkbox" id="skipR2"> Skip round two</label>
        <label class="check"><input type="checkbox" id="skipVote"> Skip council vote</label>
      </div>
    </details>
    <p class="footnote keyboard-help">Shortcuts: Ctrl/⌘ + Enter runs your question. Outside form fields, 1–6 opens a member response and V opens voting details.</p>
    <p id="template-desc" class="footnote template-desc"></p>
    <div id="next-council" hidden><strong>Model assignments for the next run</strong><ul></ul></div>
    <p id="run-feedback" class="feedback" role="status" aria-live="polite" aria-atomic="true"></p>
  </section>

  <p id="empty-state" class="empty-state">Your council’s answer and supporting perspectives will appear here.</p>
  <div id="participant-roster" class="participant-roster" aria-label="Council participants"></div>
  <div class="run-progress">
    <div class="rail" id="rail" aria-label="Analysis progress">
      <span class="step" id="step-route">01 route</span>
      <span class="step" id="r1-pill">02 round 1</span>
      <span class="step" id="step-vote">03 vote</span>
      <span class="step" id="r2-pill">04 round 2</span>
      <span class="step" id="step-verdict">05 verdict</span>
    </div>
    <div class="rail-status" id="phase" role="status" aria-live="polite">idle</div>
  </div>
  <button id="stop-run" class="button-secondary stop-button" type="button" hidden>Stop run</button>
  <p id="stop-help" class="footnote stop-help"></p>
  <a id="read-answer" class="answer-jump" href="#answer-workspace" hidden>Read council answer</a>

  <section id="answer-workspace" class="answer-workspace" aria-labelledby="answer-heading" tabindex="-1" hidden>
    <div class="answer-heading-row">
      <h2 id="answer-heading">Council answer</h2>
      <span id="answer-status" class="answer-status" role="status" aria-live="polite"></span>
    </div>
    <div id="answer-content" class="answer-content"></div>
    <section id="source-run" class="source-run" hidden aria-labelledby="source-run-heading">
      <h3 id="source-run-heading">Sources for this run</h3>
      <p id="source-run-status" class="footnote"></p>
      <div id="source-run-items"></div>
    </section>
    <div id="answer-citations" class="answer-citations"></div>
    <div id="answer-dissent" class="answer-dissent"></div>
    <p id="answer-caveat" class="caveat">Council agreement is not factual truth. Citation checks resolve references to source passages; they do not establish claim support or coverage.</p>
  </section>

  <details id="council-runtime" class="result-details" aria-labelledby="council-runtime-heading">
    <summary id="council-runtime-heading">Council models and participation</summary>
    <div class="detail-content council-runtime-content">
      <p id="council-profile" class="footnote">Loading council configuration…</p>
      <ul id="council-models"></ul>
      <p id="council-attempts" class="footnote"></p>
      <ul id="council-contributions"></ul>
    </div>
  </details>

  <details id="member-details" class="result-details">
    <summary>Council member responses</summary>
    <div class="detail-content">
      <div class="grid" id="grid"></div>
    </div>
  </details>

  <details id="technical-details" class="result-details">
    <summary>Voting, convergence, and routing details</summary>
    <div class="detail-content technical-panels">
      <div class="panel" id="classify">
        <div class="kv"><span class="k">Intent</span><span class="v" id="kv-intent">—</span></div>
        <div class="kv"><span class="k">Route</span><span class="v" id="kv-route"></span></div>
        <div id="kv-image" style="display:none"><img id="imgPreview" alt="Uploaded image preview" style="max-width:200px;max-height:120px;border-radius:var(--r1);border:1px solid var(--line)"></div>
      </div>
      <div class="panel" id="voting-panel" style="display:none">
        <div class="panel-head"><h3>Council vote</h3></div>
        <div id="vote-tally"></div>
        <div id="vote-detail" style="margin-top:14px"></div>
        <div id="human-vote" style="margin-top:16px;padding-top:14px;border-top:1px solid var(--line)">
          <div class="k">Cast your vote</div>
          <div id="vote-buttons" style="margin-top:8px;display:flex;flex-wrap:wrap;gap:6px"></div>
          <label for="vote-reason" class="field-label">Why do you vote this way? (optional)</label>
          <input type="text" id="vote-reason" maxlength="2000" placeholder="Add a short reason" style="margin-top:8px;width:100%">
          <div id="vote-status" class="footnote" style="margin:0"></div>
        </div>
      </div>
      <div class="panel" id="consensus-panel" style="display:none">
        <div class="panel-head"><h3>Convergence</h3></div>
        <div id="consensus-body"></div>
      </div>
    </div>
  </details>

  <footer class="footer" id="footer" style="display:none">
    <a id="worksheet-link">Decision worksheet</a>
    <a id="export-link" target="_blank" rel="noopener noreferrer">Export markdown</a>
    <a id="session-link" target="_blank" rel="noopener noreferrer">Session JSON</a>
    <a id="record-link">Evidence &amp; dissent</a>
    <a href="/retention">Retention &amp; trash</a>
    <span id="footprint" class="footnote" style="margin:0"></span>
    <span class="session-id" id="session-id"></span>
  </footer>
</main>

<script src="/static/agora.js" defer></script>
</body>
</html>
"""


def _page(title, eyebrow, heading, body):
    """Wrap secondary pages in the shared, responsive product shell."""
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>'
        + title
        + '</title>\n<link rel="stylesheet" href="/static/pages.css"></head>\n<body>\n'
        + '<header class="masthead">\n  <div><div class="eyebrow">'
        + eyebrow
        + "</div><h1>"
        + heading
        + '</h1></div>\n  <nav class="primary-nav" aria-label="Main navigation">'
        + '<a href="/">Council</a><a href="/sessions">Sessions</a>'
        + '<a href="/stats">Stats</a><a href="/retention">Retention</a>'
        + "</nav>\n</header>\n<main>\n"
        + body
        + "\n</main>\n</body></html>"
    )


def render_sessions(controls, rows, navigation):
    return _page(
        "Agora — Sessions",
        "Archive",
        "Past sessions",
        '<p class="page-intro"><a href="/retention">Retention &amp; trash</a></p>'
        + controls
        + '<div class="table-scroll" role="region" aria-label="Past sessions" tabindex="0">'
        + '<table><thead><tr><th scope="col">Session</th><th scope="col">Question</th>'
        '<th scope="col">Intent</th><th scope="col">State</th><th scope="col">Tokens</th>'
        '<th scope="col">Elapsed</th><th scope="col">Created</th></tr></thead><tbody>'
        + rows
        + "</tbody></table></div>"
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
    '  <div class="box"><div class="n">{estimated_responses}</div><div class="l">Estimated response rows</div></div>\n'
    "</div>\n"
    '<h2>By member</h2>\n'
    '<div class="table-scroll" role="region" aria-label="Usage by member" tabindex="0">'
    "<table>\n  <thead><tr><th scope=\"col\">Member</th><th scope=\"col\">Calls</th>"
    "<th scope=\"col\">Tokens</th><th scope=\"col\">Reasoning chunks</th>"
    "<th scope=\"col\">Average latency</th></tr></thead><tbody>\n  {member_rows}\n"
    "</tbody></table></div>\n"
    '<h2>Today — per model</h2>\n'
    '<div class="table-scroll" role="region" aria-label="Today by model" tabindex="0">'
    "<table>\n  <thead><tr><th scope=\"col\">Model</th><th scope=\"col\">Calls</th>"
    "<th scope=\"col\">Tokens</th></tr></thead><tbody>\n  {today_rows}\n"
    "</tbody></table></div>\n"
    '<p class="note">Recorded usage totals include estimates where exact usage was unavailable. '
    "Session JSON identifies estimated and unknown usage.</p>",
)
