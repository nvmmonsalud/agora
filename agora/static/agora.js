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

marked.setOptions({breaks: true, gfm: true});
// Every model text path uses this policy. Model images are forbidden even when
// local/data URLs would otherwise pass CSP (uploaded previews use a separate img).
DOMPurify.addHook('afterSanitizeAttributes', function(node) {
  if (node.hasAttribute && node.hasAttribute('class')) {
    // Classes are the application's vocabulary. Model text keeps only the code-language hint
    // the highlighter reads; anything else could dress a link as a resolved citation.
    const kept = node.tagName === 'CODE'
      ? node.getAttribute('class').split(/\s+/).filter(name => /^language-[A-Za-z0-9_+-]+$/.test(name))
      : [];
    if (kept.length) node.setAttribute('class', kept.join(' '));
    else node.removeAttribute('class');
  }
  if (node.tagName === 'A') {
    const href = node.getAttribute('href') || '';
    // Allow only explicit web links and local fragment navigation. Do not allow
    // protocol-relative URLs, custom schemes, credentials or control characters.
    let safe = /^#[A-Za-z0-9_-]*$/.test(href);
    try {
      const parsed = new URL(href);
      safe = /^https?:$/.test(parsed.protocol) && !parsed.username && !parsed.password
        && !/[\u0000-\u0020\u007f]/.test(href);
    } catch (_) {}
    // A citation marker is never a link the model chose. Compare without invisible or
    // spacing characters: a zero-width space before "[src_" used to pass this check.
    const label = (node.textContent || '').replace(/[\p{Cf}\p{Z}\s]/gu, '');
    if (/^\[?src_/i.test(label)) safe = false;
    if (!safe) node.removeAttribute('href');
    node.setAttribute('target', '_blank');
    node.setAttribute('rel', 'noopener noreferrer');
  }
});
function renderMarkdown(text) {
  const clean = DOMPurify.sanitize(marked.parse(text || ""), {
    USE_PROFILES: {html: true},
    // Model text is content, never a control. Without ids it still reached the page's own
    // controls by reference: <label for="go"> pressed Run analysis when the reader clicked it.
    FORBID_TAGS: ['img', 'picture', 'source', 'video', 'audio', 'style', 'form', 'input',
      'label', 'button', 'select', 'option', 'optgroup', 'textarea', 'output', 'datalist',
      'fieldset', 'dialog', 'map', 'area'],
    FORBID_ATTR: ['style', 'src', 'srcset', 'id', 'name', 'for', 'form', 'usemap',
      'popover', 'popovertarget', 'popovertargetaction', 'commandfor', 'command',
      // Legacy attributes that load an image without an <img>.
      'background', 'poster'],
  });
  return clean;
}
function highlightMarkdown(container) {
  // Highlighter operates on sanitized textContent, never raw model markup.
  if (typeof container.querySelectorAll !== 'function') return;
  container.querySelectorAll('pre code').forEach(node => hljs.highlightElement(node));
}
// The mark is a monogram, not an emoji. Emoji-as-iconography is the first thing
// that makes an interface read as machine-generated.
const mark = n => (n || "?").replace(/^The\s+/i, "").trim().charAt(0).toUpperCase();

const council = [
  {id:"herald",    emoji:"⚡", name:"The Herald",   role:"Classifies"},
  {id:"scholar",   emoji:"🔍", name:"The Scholar",  role:"Long context"},
  {id:"seer",      emoji:"👁️", name:"The Seer",     role:"Vision + code"},
  {id:"sage",      emoji:"🧠", name:"The Sage",     role:"Reasoning"},
  {id:"moderator", emoji:"🎭", name:"The Moderator",role:"Synthesis"},
  {id:"arbiter",   emoji:"👑", name:"The Arbiter",  role:"Final word"},
];

let configuredCouncil = null;
let savedCouncilShown = false;

function renderCouncilRuntime(data, saved = false) {
  const profile = document.getElementById("council-profile");
  const roster = document.getElementById("council-models");
  const attempts = document.getElementById("council-attempts");
  const outcomes = document.getElementById("council-contributions");
  if (!profile || !roster || !attempts || !outcomes) return;
  const config = data?.profile;
  const members = Array.isArray(data?.roster) ? data.roster : [];
  const route = Array.isArray(data?.route) ? data.route : [];
  const profiles = {standard: "Standard council", free_walkthrough: "Free walkthrough"};
  const profileName = config ? (profiles[config.id] || config.id) : "Council profile unknown";
  let context = config ? (config.text_only ? "Text only" : "Image-capable members available") : "";
  if (config?.execution === "injected_client") context += " · Injected client";
  if (config?.execution === "configured_providers") context += " · Live provider mode";
  const mode = saved ? (data?.mode || "Run mode unknown") : "";
  const selection = saved || !config ? "" : (data.templateName || "Available assignments");
  profile.textContent = [profileName, context, mode, selection].filter(Boolean).join(" · ");
  roster.textContent = "";
  outcomes.textContent = "";
  attempts.textContent = "";
  const append = (list, value) => {
    const li = document.createElement("li");
    li.textContent = value;
    list.appendChild(li);
  };
  members.forEach(member => {
    let position = "";
    if (saved && route.length) position = route.includes(member.id) ? " · Routed" : "";
    append(roster, [member.name, member.provider || "Provider unknown", member.model].join(" · ") +
      (member.vision ? " · Image input" : "") + position);
  });
  if (!members.length && saved) append(roster, "Configured roster unknown for this saved run.");
  if (!saved) return;
  const account = config?.execution === "injected_client" ? " to the injected client" : "";
  const count = (data?.attempts || []).length;
  const recordKind = data?.records_submissions ? "Submitted attempt " : "Recorded attempt ";
  attempts.textContent = data?.attempt_capture_known
    ? count + " inference attempts submitted" + account
    : "Submitted inference attempts unknown · " + count + " ledger entries recorded";
  const memberName = id => members.find(member => member.id === id)?.name || id || "Unknown member";
  (data?.contributions || []).forEach(row => {
    const answer = row.answer_kind === "visible" ? " · Visible response" : "";
    append(outcomes, (row.member_name || memberName(row.member_id)) + " · Round " +
      row.round + " · " + row.status + answer);
  });
  (data?.attempts || []).forEach(row => {
    append(outcomes, memberName(row.member_id) + " · " + (row.phase || "Phase unknown") +
      " · " + (row.provider || "Provider unknown") + " · " + (row.model || "Model unknown") +
      " · " + recordKind + (row.attempt ?? "unknown") + " · " + (row.outcome || "Outcome unknown"));
  });
  (data?.refusals || []).forEach(row => {
    append(outcomes, memberName(row.member_id) + " · " + row.phase + " · " +
      row.provider + " · " + row.model + " · " + row.message + " · Inference skipped");
  });
}

function renderDissent(status, metricStatus, faultLine, assessment) {
  const box = document.getElementById("answer-dissent");
  if (!box) return;
  if (!status) {
    box.textContent = "";
    return;
  }
  const assessed = assessment ?? (status === "completed" && metricStatus === "available");
  box.textContent = assessed && faultLine
    ? "Judge-reported disagreement: " + faultLine
    : assessed ? "The judge recorded no specific fault line."
    : "Dissent unassessed." + (faultLine ? " The judge recorded this fault line from available responses: " + faultLine : "");
}

function renderParticipantRoster(memberIds = null, names = window._councilNames || {}) {
  const roster = document.getElementById("participant-roster");
  if (!roster) return;
  roster.innerHTML = "";
  council.filter(member => !memberIds || memberIds.includes(member.id)).forEach(member => {
    const name = names[member.id] || member.name;
    const chip = document.createElement("span");
    chip.className = "participant";
    chip.textContent = name;
    roster.appendChild(chip);
  });
}
renderParticipantRoster();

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
    <div class="citations" id="citations-${m.id}" hidden></div>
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
      c.meta.textContent = "working… " + secs + "s";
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
    renderCitations(c.card.id.replace("card-", ""), null);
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
  const answer = document.getElementById("answer-content");
  if (answer) answer.textContent = "";
  const answerStatus = document.getElementById("answer-status");
  if (answerStatus) answerStatus.textContent = "Waiting for the Arbiter's synthesis.";
  const answerCitations = document.getElementById("answer-citations");
  if (answerCitations) answerCitations.innerHTML = "";
  renderDissent();
  savedCouncilShown = false;
  document.getElementById("next-council").hidden = true;
  arbiterResponses = [];
  setPhase("idle");
  const selectedTemplate = (window._templateMap || {})[document.getElementById("template").value];
  if (selectedTemplate) applyCouncilSkin(selectedTemplate);
  else applyCouncilSkin(null);
  const answerJump = document.getElementById("read-answer");
  if (answerJump) answerJump.hidden = true;
  renderSources([], "not submitted");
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
  window._faultLine = null;
  window._pollErrorCode = null;
  r1Pill.classList.remove("active"); r2Pill.classList.remove("active");
  RAIL.forEach(id => { const st = document.getElementById(id); if (st) st.classList.remove("on", "active", "past"); });
}

function renderCitations(memberId, report, sessionId) {
  const box = document.getElementById("citations-" + memberId);
  if (!box) return;
  renderCitationReport(box, report, sessionId);
}

function renderCitationReport(box, report, sessionId) {
  box.innerHTML = "";
  box.hidden = !report || report.status === "not_applicable";
  if (box.hidden) return;
  const summary = document.createElement("p");
  summary.textContent = "Citation check: " + report.status + " · " + report.resolved_count + " resolved · " + report.invalid_count + " invalid. Claim support and coverage unchecked.";
  box.appendChild(summary);
  (report.items || []).forEach(item => {
    if (item.status === "resolved" && /^src_[0-9a-f]{16}$/.test(item.source_id) && Number.isInteger(item.start_line) && Number.isInteger(item.end_line) && sessionId) {
      const link = document.createElement("a");
      link.className = "source-reference";
      link.textContent = item.source_name + " L" + item.start_line + "–L" + item.end_line;
      link.href = "/sessions/" + encodeURIComponent(sessionId) + "/sources/" + item.source_id + "?start=" + item.start_line + "&end=" + item.end_line;
      box.appendChild(link);
    } else {
      const invalid = document.createElement("p");
      invalid.textContent = "Invalid reference: " + item.status + " · " + item.marker;
      box.appendChild(invalid);
    }
  });
  if (report.limit_exceeded) {
    const warning = document.createElement("p");
    warning.textContent = "Reference limit exceeded; additional markers were not checked.";
    box.appendChild(warning);
  }
}

function renderSources(sources, status) {
  window._sourceCount = sources.length;
  const panel = document.getElementById("source-run");
  const items = document.getElementById("source-run-items");
  items.innerHTML = "";
  panel.hidden = !sources.length;
  document.getElementById("source-run-status").textContent = "Source state: " + status + ". Untrusted source material, not independently verified.";
  sources.forEach(source => {
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = source.name + (source.id ? " · " + source.id : "");
    const text = document.createElement("pre");
    text.textContent = source.text;
    details.appendChild(summary); details.appendChild(text); items.appendChild(details);
  });
}

// The final answer is always the Arbiter's response. Preserve the earlier
// Arbiter round when a later round was skipped; never promote peer text.
function answerFor(memberId, text, citations, sessionId, state = "available") {
  if (memberId !== "arbiter") return;
  const content = document.getElementById("answer-content");
  const status = document.getElementById("answer-status");
  if (content) {
    try { content.innerHTML = renderMarkdown(text || ""); highlightMarkdown(content); }
    catch (_) { content.textContent = text || ""; }
  }
  if (status) status.textContent = state === "available" && text ? "Arbiter synthesis" : state;
  const box = document.getElementById("answer-citations");
  if (box) renderCitationReport(box, citations, sessionId);
}

// Unsourced terminal events have no citation projection. Keep the streamed
// Arbiter rounds independently; a supplied terminal projection replaces them.
let arbiterResponses = [];
function rememberArbiterResponse(response) {
  if (response.member_id !== "arbiter") return;
  const previous = arbiterResponses.find(row => row.round === response.round) || {};
  arbiterResponses = arbiterResponses.filter(row => row.round !== response.round);
  arbiterResponses.push({...previous, ...response});
}

function renderAnswerOutcome(sessionStatus, responses, sessionId) {
  const rows = responses.filter(row => row.member_id === "arbiter")
    .slice().sort((left, right) => left.round - right.round);
  const answer = rows.filter(row => row.text && row.text.trim()).slice(-1)[0];
  const latest = rows.slice(-1)[0];
  answerFor("arbiter", answer ? answer.text : "", answer && answer.citations, sessionId);
  const status = document.getElementById("answer-status");
  if (!status) return;
  const run = sessionStatus === "completed" ? "Completed" : "Session " + sessionStatus;
  if (!answer) {
    status.textContent = run + " · final answer unavailable; review member responses below";
    return;
  }
  const outcome = answer.status === "running"
    ? "unfinished; terminal member status unavailable" : (answer.status || "status unknown");
  let retained = "";
  if (latest.round > answer.round) {
    retained = latest.round === 2 && latest.status === "skipped"
      ? " retained; round two skipped"
      : " retained; round " + latest.round + " " + (latest.status || "status unknown");
  }
  status.textContent = run + " · Arbiter round " + answer.round + " answer " + outcome + retained;
}

let confirmedPdfSources = [];
let pendingPdfSource = null;
let pdfPreviewGeneration = 0;
let pdfConfirming = false;

function validateSourceSet(sources) {
  if (sources.length > 4) throw new Error("At most four sources are allowed.");
  let total = 0;
  for (const source of sources) {
    source.text = source.text.replace(/^\uFEFF+/, "").replace(/\r\n?/g, "\n");
    const bytes = new TextEncoder().encode(source.text).length;
    if (!source.text.trim() || /[\x00-\x08\x0B\x0C\x0E-\x1F\x7F-\x9F]/.test(source.text)) throw new Error("Sources must contain plain text without binary/control characters.");
    if (bytes > 16384) throw new Error("Each source is limited to 16 KiB of UTF-8 text.");
    total += bytes;
  }
  if (total > 32768) throw new Error("Combined source text exceeds 32 KiB.");
  return sources;
}

async function collectSources(options = {}) {
  const sources = [];
  const text = document.getElementById("source-text").value || "";
  if (text.trim()) sources.push({name:document.getElementById("source-name").value, text});
  const files = Array.from(document.getElementById("source-files").files || []);
  const selectedPdf = document.getElementById("pdf-source-file").files[0];
  if (selectedPdf && !options.ignoreUnconfirmedPdf) throw new Error("Preview and confirm the selected PDF, or clear it, before running.");
  if (sources.length + files.length + confirmedPdfSources.length > 4) throw new Error("At most four sources are allowed.");
  for (const file of files) {
    if (!/\.(txt|md)$/i.test(file.name)) throw new Error("Sources must be UTF-8 .txt or .md files.");
    if (file.size > 32771) throw new Error("Source file is too large (16 KiB after newline normalization).");
    let content;
    try { content = new TextDecoder("utf-8", {fatal:true, ignoreBOM:true}).decode(await file.arrayBuffer()); }
    catch (error) { throw new Error("Source file must be valid UTF-8 text."); }
    sources.push({name:file.name, filename:file.name, text:content});
  }
  sources.push(...confirmedPdfSources.map(source => ({...source})));
  return validateSourceSet(sources);
}

function clearPdfPreview(message = "") {
  pdfPreviewGeneration += 1;
  pendingPdfSource = null;
  document.getElementById("pdf-preview").hidden = true;
  document.getElementById("pdf-preview-text").value = "";
  document.getElementById("pdf-preview-summary").textContent = message;
  document.getElementById("pdf-confirm-button").disabled = true;
}

async function previewSelectedPdf(generation) {
  const input = document.getElementById("pdf-source-file");
  const file = input.files && input.files[0];
  if (!file) throw new Error("Choose a PDF to preview.");
  if (!/\.pdf$/i.test(file.name)) throw new Error("Choose a file with a .pdf name.");
  if (file.size > 16384) throw new Error("PDF exceeds the 16 KiB source limit.");
  const bytes = new Uint8Array(await file.arrayBuffer());
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  }
  const response = await agoraFetch("/api/sources/pdf/preview", {
    method: "POST",
    headers: {"Content-Type":"application/json"},
    body: JSON.stringify({filename:file.name, data_base64:btoa(binary)}),
  });
  const result = await response.json().catch(() => ({}));
  if (generation !== pdfPreviewGeneration) return;
  if (!response.ok) {
    const reason = result.error || result.detail?.error || result.detail;
    throw new Error(typeof reason === "string" ? "PDF preview refused: " + reason : "PDF preview was refused.");
  }
  const candidate = {name:result.name, filename:result.filename, text:result.text};
  const existing = await collectSources({ignoreUnconfirmedPdf:true});
  if (generation !== pdfPreviewGeneration) return;
  validateSourceSet([...existing, candidate]);
  pendingPdfSource = candidate;
  document.getElementById("pdf-confirm-button").disabled = false;
  document.getElementById("pdf-preview-text").value = result.text;
  document.getElementById("pdf-preview-summary").textContent = file.name + " · " + result.page_count + " pages · page markers are included in the source text.";
  document.getElementById("pdf-preview").hidden = false;
}

document.getElementById("pdf-preview-button").addEventListener("click", async () => {
  const status = document.getElementById("source-status");
  const button = document.getElementById("pdf-preview-button");
  const generation = ++pdfPreviewGeneration;
  pendingPdfSource = null;
  document.getElementById("pdf-preview").hidden = true;
  document.getElementById("pdf-preview-text").value = "";
  document.getElementById("pdf-confirm-button").disabled = true;
  button.disabled = true;
  status.textContent = "Preparing bounded PDF preview…";
  try {
    await previewSelectedPdf(generation);
    if (generation !== pdfPreviewGeneration) return;
    status.textContent = "Review the extracted text and confirm it before use.";
  } catch (error) {
    if (generation === pdfPreviewGeneration) {
      clearPdfPreview("PDF preview unavailable.");
      status.textContent = error.message;
    }
  } finally {
    button.disabled = false;
  }
});

document.getElementById("pdf-source-file").addEventListener("change", () => {
  clearPdfPreview("Preview the selected PDF before using it.");
});

document.getElementById("pdf-confirm-button").addEventListener("click", async () => {
  if (!pendingPdfSource || pdfConfirming) return;
  pdfConfirming = true;
  const generation = pdfPreviewGeneration;
  const candidate = pendingPdfSource;
  const button = document.getElementById("pdf-confirm-button");
  button.disabled = true;
  try {
    const existing = await collectSources({ignoreUnconfirmedPdf:true});
    if (generation !== pdfPreviewGeneration || pendingPdfSource !== candidate) return;
    validateSourceSet([...existing, candidate]);
    confirmedPdfSources.push(candidate);
    document.getElementById("pdf-source-file").value = "";
    clearPdfPreview("PDF text added. The original PDF bytes were discarded from this composer.");
    document.getElementById("source-status").textContent = "Extracted PDF text confirmed for the next run.";
  } catch (error) {
    document.getElementById("source-status").textContent = error.message;
  } finally {
    pdfConfirming = false;
    button.disabled = !pendingPdfSource;
  }
});

document.getElementById("pdf-cancel-button").addEventListener("click", () => {
  document.getElementById("pdf-source-file").value = "";
  clearPdfPreview("PDF preview discarded.");
});

document.getElementById("clear-sources").addEventListener("click", () => {
  document.getElementById("source-text").value = "";
  document.getElementById("source-files").value = "";
  document.getElementById("pdf-source-file").value = "";
  confirmedPdfSources = [];
  clearPdfPreview();
  document.getElementById("source-status").textContent = "Sources cleared for the next run. Stored sessions are unchanged.";
});

function setControlsDisabled(state) {
  ["go", "forceAll", "skipR2", "skipVote", "imgBtn", "bgRun", "source-name", "source-text", "source-files", "pdf-source-file", "pdf-preview-button", "pdf-confirm-button", "pdf-cancel-button", "clear-sources"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.disabled = state || (id === "imgBtn" && textOnlyControl);
  });
}

// Only the current observation may mutate run-specific UI after awaiting I/O.
// Superseding observation stops polling/rendering, not the durable background job.
let displayGeneration = 0;
const textOnlyControl = Boolean(document.getElementById("imgBtn")?.disabled);
let foregroundController = null;
let foregroundStopRequested = false;
let observingBackground = false;
let backgroundSessionKnown = false;
let backgroundQueuePending = false;

function compactAcceptedSetup() {
  ["source-inputs", "run-options"].forEach(id => {
    const details = document.getElementById(id);
    if (details) details.open = false;
  });
}

function showObservationFailure(message, status = "Session status unknown") {
  setFeedback(message);
  const answerStatus = document.getElementById("answer-status");
  if (answerStatus) answerStatus.textContent = status + " · results unavailable; reopen the session to retry.";
}

function setFeedback(message) {
  const feedback = document.getElementById("run-feedback");
  if (feedback) {
    feedback.textContent = message || "";
    feedback.hidden = !message;
  }
}

function setRunning(running, background = false) {
  const stop = document.getElementById("stop-run");
  if (stop) {
    stop.hidden = !running;
    stop.textContent = background ? "Stop watching" : "Stop run";
  }
  const help = document.getElementById("stop-help");
  if (help) help.textContent = running
    ? (background ? "Once queued, the background job continues after you stop watching." : "Stopping requests cancellation and ends this browser stream.") : "";
  const ws = document.getElementById("answer-workspace");
  if (ws) ws.hidden = false;
  const empty = document.getElementById("empty-state");
  if (empty && running) empty.hidden = true;
  const members = document.getElementById("member-details");
  if (members && running) members.open = true;
  if (members && !running) members.open = false;
  const technical = document.getElementById("technical-details");
  if (technical && !running) technical.open = false;
}

function stopWatching() {
  if (observingBackground) {
    const known = backgroundSessionKnown;
    const pending = backgroundQueuePending;
    ++displayGeneration;
    setControlsDisabled(false);
    setRunning(false);
    observingBackground = false;
    backgroundQueuePending = false;
    setFeedback(known
      ? "Stopped watching. The background job continues running."
      : pending
        ? "Stopped watching while the queue request was pending. If accepted, the background job continues running."
        : "Stopped before the background job was queued; no job was started.");
    setPhase(known ? "background job continues" : (pending ? "queue request pending" : "stopped before queue"));
    return;
  }
  if (!foregroundController) return;
  foregroundStopRequested = true;
  setFeedback("Cancellation requested. The browser is stopping observation; durable server cancellation is not confirmed.");
  foregroundController.abort();
}
const stopButton = document.getElementById("stop-run");
if (stopButton) stopButton.addEventListener("click", stopWatching);

async function convene(opts) {
  if (document.getElementById("go").disabled) return;
  const q = document.getElementById("q").value.trim();
  if (!q) { setFeedback("Enter a question before running analysis."); document.getElementById("q").focus(); return; }
  const generation = ++displayGeneration;
  setControlsDisabled(true);
  setFeedback("");
  const background = document.getElementById("bgRun").checked;
  observingBackground = background;
  backgroundSessionKnown = false;
  backgroundQueuePending = false;
  setRunning(true, background);
  foregroundController = background ? null : new AbortController();
  foregroundStopRequested = false;
  reset();
  setPhase("classifying");

  const budget = parseInt(document.getElementById("budget").value || "0", 10) || 0;
  const body = {
    question: q,
    force_all: document.getElementById("forceAll").checked,
    skip_round2: document.getElementById("skipR2").checked,
    skip_vote: document.getElementById("skipVote").checked,
    max_session_tokens: budget,
  };
  try {
    body.sources = await collectSources();
    if (generation !== displayGeneration) return;
    if (foregroundStopRequested) {
      setControlsDisabled(false);
      setRunning(false);
      const answerStatus = document.getElementById("answer-status");
      if (answerStatus) answerStatus.textContent = "Stopped before dispatch; no session status is available.";
      foregroundController = null;
      return;
    }
    renderSources(body.sources, "selected for submission; IDs appear in the stored record");
    document.getElementById("source-status").textContent = body.sources.length + " sources selected.";
  } catch (error) {
    if (generation !== displayGeneration) return;
    setPhase("sources rejected");
    document.getElementById("source-status").textContent = error.message;
    setControlsDisabled(false);
    setRunning(false);
    setFeedback(error.message);
    return;
  }
  if (!textOnlyControl && window._imageDataUrl) body.image_data_url = window._imageDataUrl;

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
      backgroundQueuePending = true;
      const resp = await agoraFetch("/api/council/async", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(body),
      });
      const start = await resp.json().catch(() => ({}));
      if (generation !== displayGeneration) return;
      backgroundQueuePending = false;
      if (!resp.ok || !start.session_id) {
        throw new Error(start.error || `Request rejected (${resp.status})`);
      }
      rememberSession(start.session_id);
      compactAcceptedSetup();
      backgroundSessionKnown = true;
      document.getElementById("footprint").textContent =
        "queued as " + start.session_id + " — you can close this tab; it keeps running.";
      await pollBackground(start.session_id, generation, "background");
    } catch (err) {
      if (generation !== displayGeneration) return;
      setPhase("background error");
      document.getElementById("footprint").textContent = err.message;
      setFeedback(err.message || "Background request failed.");
      setRunning(false);
      backgroundQueuePending = false;
    } finally {
      if (generation === displayGeneration) {
        setControlsDisabled(false); setRunning(false);
        observingBackground = false; backgroundSessionKnown = false; backgroundQueuePending = false;
      }
    }
    return;
  }

  let resp;
  try {
    resp = await agoraFetch(endpoint, {
      method: "POST",
      signal: foregroundController.signal,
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
    compactAcceptedSetup();
  } catch (err) {
    if (generation !== displayGeneration) return;
    setPhase("request rejected");
    document.getElementById("footprint").textContent = err.message;
    setFeedback(foregroundStopRequested ? "Cancellation requested. Browser observation stopped; server cancellation is not confirmed." : err.message || "Request failed.");
    const answerStatus = document.getElementById("answer-status");
    if (answerStatus) answerStatus.textContent = foregroundStopRequested ? "Observation stopped; terminal session status unknown." : "Run request failed before a final answer was available.";
    setControlsDisabled(false);
    setRunning(false);
    foregroundController = null;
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
      const lines = buf.split("\n");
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
    setFeedback(foregroundStopRequested ? "Cancellation requested. Browser observation stopped; server cancellation is not confirmed." : err.message || "Stream interrupted.");
    const answerStatus = document.getElementById("answer-status");
    if (answerStatus) answerStatus.textContent = foregroundStopRequested ? "Observation stopped; terminal session status unknown." : "Stream interrupted; final session status unknown.";
  } finally {
    if (generation === displayGeneration) { setControlsDisabled(false); setRunning(false); }
    foregroundController = null;
  }
  if (generation !== displayGeneration) return;
  observingBackground = false;
  backgroundSessionKnown = false;
  if (foregroundStopRequested) return;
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
  setFeedback("The stream ended without a terminal session status.");
  const answerStatus = document.getElementById("answer-status");
  if (answerStatus) answerStatus.textContent = "No terminal session status; visible Arbiter output may be partial.";
}

// Keyboard shortcuts (Phase 8)
document.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
    if (e.target && /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(e.target.tagName) && e.target.id !== "q") return;
    e.preventDefault();
    document.getElementById('go').click();
  }
  if (e.key >= '1' && e.key <= '6' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    const target = e.target && e.target.tagName;
    if (!/^(INPUT|TEXTAREA|SELECT|BUTTON|SUMMARY)$/.test(target || "")) {
      const idx = parseInt(e.key) - 1;
      const allCards = document.querySelectorAll('.card');
      if (allCards[idx]) {
        const details = document.getElementById('member-details');
        if (details) details.open = true;
        allCards[idx].setAttribute('tabindex', '-1');
        allCards[idx].scrollIntoView({ behavior: 'smooth', block: 'center' });
        allCards[idx].focus();
      }
    }
  }
  if (e.key === 'v' && !e.ctrlKey && !e.metaKey && !e.altKey) {
    const tgt = e.target && e.target.tagName;
    if (!/^(INPUT|TEXTAREA|SELECT|BUTTON|SUMMARY)$/.test(tgt || "")) {
      const details = document.getElementById('technical-details');
      if (details) details.open = true;
      const panel = document.getElementById('voting-panel');
      if (panel) panel.style.display = 'block';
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
  configuredCouncil = {profile: data.profile, roster: data.roster};
  applyCouncilSkin(map[templateSelect.value] || null);
}).catch(() => {
  const profile = document.getElementById("council-profile");
  if (profile && !savedCouncilShown) profile.textContent = "Council configuration unavailable.";
});
function configuredAssignments(t) {
  const roster = configuredCouncil?.roster || [];
  return t ? (t.members || []).flatMap(member => {
    const assignment = roster.find(entry => entry.id === member.id);
    return assignment ? [{...assignment, name: member.name || assignment.name}] : [];
  }) : roster;
}
// Re-skin the cards immediately when a council is chosen, so the switch is
// visible before anything runs. Base council is restored for "auto-routed".
function applyCouncilSkin(t) {
  if (savedCouncilShown) return;
  const names = {};
  council.forEach(base => {
    const ov = t ? (t.members || []).find(m => m.id === base.id) : null;
    const set = (sel, val) => {
      const el = document.querySelector("#card-" + base.id + " " + sel);
      if (el) el.textContent = val;
    };
    set(".name", (ov && ov.name) || base.name);
    set(".mark", mark((ov && ov.name) || base.name));
    const configured = configuredCouncil?.roster?.find(member => member.id === base.id);
    set(".role", textOnlyControl && base.id === "seer" ? (configured?.role || "Code and design")
      : (ov && ov.role) || configured?.role || base.role);
    names[base.id] = (ov && ov.name) || base.name;
  });
  renderParticipantRoster(t ? (t.members || []).map(member => member.id) : null, names);
  if (configuredCouncil) {
    renderCouncilRuntime({...configuredCouncil, roster: configuredAssignments(t), templateName: t?.name});
  }
}
templateSelect.addEventListener("change", () => {
  const t = window._templateMap[templateSelect.value];
  document.getElementById("template-desc").textContent =
    t ? t.description + " — " + t.members.length + " members" : "";
  if (savedCouncilShown) {
    const preview = document.getElementById("next-council");
    const assignments = configuredAssignments(t);
    preview.querySelector("ul").replaceChildren(...assignments.map(member => {
      const item = document.createElement("li");
      item.textContent = [member.name, member.provider, member.model].join(" · ");
      return item;
    }));
    preview.hidden = false;
  } else {
    applyCouncilSkin(t || null);
  }
});

document.getElementById("go").onclick = () => convene({});

// Image upload
document.getElementById("imgBtn").onclick = () => document.getElementById("img").click();
document.getElementById("img").onchange = async (e) => {
  const file = e.target.files[0];
  if (!file || textOnlyControl) return;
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
  document.getElementById("export-link").href = "/api/sessions/" + encodeURIComponent(sid) + "/export.md";
  document.getElementById("session-link").href = "/api/sessions/" + encodeURIComponent(sid);
  document.getElementById("record-link").href = "/sessions/" + encodeURIComponent(sid) + "/record";
  document.getElementById("worksheet-link").href = "/sessions/" + encodeURIComponent(sid) + "/worksheet";
}

function pollBackground(sid, generation = ++displayGeneration, observedMode = null) {
  return new Promise(resolve => {
    let httpFailures = 0;
    const tick = async () => {
      if (generation !== displayGeneration) return resolve();
      let resp = null;
      let s = null;
      try {
        resp = await agoraFetch("/api/council/async/" + encodeURIComponent(sid));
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
          showObservationFailure(document.getElementById("footprint").textContent);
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
        showObservationFailure(document.getElementById("footprint").textContent);
        return resolve();
      }
      // Terminal outcome from the authoritative poll endpoint. Render stored
      // results honestly for every terminal status — partial results still
      // export and replay; failure keeps the session link.
      try {
        await loadFinishedSession(sid, status, generation, {...s, observedMode});
      } catch (e) {
        if (generation !== displayGeneration) return resolve();
        setPhase(status + " (background)");
        document.getElementById("footprint").textContent =
          status + (s.error_code ? " · " + s.error_code : "") +
          " · results unavailable: " + ((e && e.message) || e);
        showObservationFailure(document.getElementById("footprint").textContent, "Session " + status);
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
    const resp = await agoraFetch("/api/sessions/" + encodeURIComponent(sid));
    const data = await resp.json().catch(() => ({}));
    if (resp.ok && data && !data.error) session = data;
  } catch (e) { session = null; }
  if (generation !== displayGeneration) return;
  if (!session) {
    setPhase((pollStatus || "session") + " — results unavailable");
    showObservationFailure("Saved results could not be loaded. Reopen this session to retry.", "Session " + (pollStatus || "status unknown"));
    return;
  }
  let votes = null;
  try { votes = await (await agoraFetch("/api/sessions/" + encodeURIComponent(sid) + "/votes")).json(); } catch (e) { /* optional */ }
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
  setRunning(false);
  renderSources(session.sources || [], session.source_status || "unavailable");
  // Only an explicit "completed" status reads as a complete run. Legacy rows
  // carry no status; trust the poll outcome that led us here, and label
  // anything else honestly.
  const status = session.status || pollStatus || "legacy_unverified";
  observingBackground = false;
  backgroundSessionKnown = false;
  const workspace = document.getElementById("answer-workspace");
  if (workspace) workspace.hidden = false;
  const empty = document.getElementById("empty-state");
  if (empty) empty.hidden = true;
  const runningMembers = document.getElementById("member-details");
  if (runningMembers) runningMembers.open = false;
  const participation = session.participation;
  const names = {};
  const roles = {};
  (participation?.roster || []).forEach(member => {
    names[member.id] = member.name;
    roles[member.id] = member.role;
  });
  (session.responses || []).forEach(r => { names[r.member_id] = r.member_name; });
  window._councilNames = names;
  for (const member of council) {
    const id = member.id;
    for (const [selector, value] of [
      [".name", names[id] || id], [".mark", mark(names[id] || id)], [".role", roles[id] || ""],
    ]) {
      const element = document.querySelector("#card-" + id + " " + selector);
      if (element) element.textContent = value;
    }
  }
  renderParticipantRoster(session.route?.length ? session.route
    : [...new Set((session.responses || []).map(response => response.member_id))]);
  savedCouncilShown = true;
  renderCouncilRuntime(participation || {mode: session.mode}, true);
  const answerJump = document.getElementById("read-answer");
  if (answerJump) answerJump.hidden = false;

  (session.responses || []).forEach(r => {
    if (r.tokens != null) window._sessTokens += r.tokens;
    window._sessCalls += 1;
    const c = cards[r.member_id];
    if (!c) return;
    if (r.status === "skipped" && !r.text && c.buffer) {
      c.status.textContent = "skipped";
      c.meta.textContent = "R" + r.round + " skipped · previous answer retained";
      return;
    }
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
      try { c.body.innerHTML = renderMarkdown(r.text); highlightMarkdown(c.body); }
      catch (e) { c.body.textContent = r.text || ""; }
    }
    // tokens/elapsed may be null on failed/cancelled/inflight rows: label the
    // absence instead of presenting a fabricated zero as observed usage.
    const elapsedTxt = r.elapsed != null ? r.elapsed.toFixed(1) + "s" : "elapsed unknown";
    const tokensTxt = r.tokens != null ? r.tokens + " tokens" : "tokens unknown";
    c.buffer = r.text || "";
    c.meta.textContent = "R" + r.round + " · " + elapsedTxt + " · " + tokensTxt;
    renderCitations(r.member_id, r.citations, session.id);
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
  const runMode = participation?.mode || session.mode || pollOutcome?.observedMode;
  const phaseMode = {foreground: "saved foreground", background: "background"}[runMode] || "saved session";
  setPhase((complete ? "complete" : status) + " (" + phaseMode + ")");
  // Never present a missing total/elapsed as an observed zero.
  let tokensLabel = "tokens unknown";
  if (session.total_tokens != null) tokensLabel = session.total_tokens.toLocaleString() + " tokens";
  else if (window._sessTokens > 0) tokensLabel = window._sessTokens.toLocaleString() + " tokens (response sum)";
  const hasLedger = session.usage && (session.usage.calls > 0 || participation?.attempt_capture_known);
  if (hasLedger) {
    window._sessCalls = session.usage.calls;
    window._sessTokens = session.usage.total_tokens;
  }
  const elapsedLabel = session.elapsed_total != null ? " · " + session.elapsed_total.toFixed(0) + "s" : " · elapsed unknown";
  const unit = participation && !participation.attempt_capture_known ? " recorded ledger entries" : " calls";
  const callsLabel = hasLedger ? window._sessCalls + unit : "calls unavailable (legacy/unrecorded)";
  let fp = (runMode ? runMode + " run" : "run mode unknown") + " · " + callsLabel + " · " + tokensLabel + elapsedLabel;
  if (session.usage) fp += usageCaveat(session.usage);
  if (!complete) fp += " · " + status;
  const errorCode = session.error_code || pollError;
  if (errorCode) fp += " · " + errorCode;
  const metric = session.metric_status || pollMetric;
  if (metric && metric !== "available" && metric !== "pending") {
    fp += " · convergence metric " + metric;
  }
  document.getElementById("footprint").textContent = fp;
  renderAnswerOutcome(status, session.responses || [], session.id);
  renderDissent(status, metric, session.fault_line, participation?.dissent?.assessed);
  if (status !== "completed") setFeedback("Session " + status + (errorCode ? " · " + errorCode : "") + ". Review partial results below.");
  else setFeedback("");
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
    renderParticipantRoster(evt.route);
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
    detail.innerHTML += `<div style="color:var(--warn)">${esc(evt.member)} skipped (budget)</div>`;
    return;
  }
  if (evt.type === "skip" && cards[evt.member]) {
    rememberArbiterResponse({member_id:evt.member, round:evt.round || 1, status:"skipped", text:""});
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
    // The absolute 0-100 scale is a single judge's estimate and is not calibrated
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
      + `<div class="caveat">Scored by the router model using the available responses from both rounds. The absolute 0–100 scale is one model’s uncalibrated estimate.</div>`;
    // Display the saved assessment when the session reaches its terminal state.
    window._faultLine = evt.fault_line;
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
    // Deadline/cleanup can persist a partial answer without a member-end event.
    // Reconcile the authoritative saved projection, in round order like replay.
    (evt.citation_responses || []).forEach(response => {
      const card = cards[response.member_id];
      if (!card) return;
      if (response.status === "skipped" && !response.text && card.buffer) {
        card.status.textContent = "skipped";
        card.meta.textContent = "R" + response.round + " skipped · previous answer retained";
        return;
      }
      card.status.textContent = response.status === "completed" ? "done" : response.status;
      card.status.className = response.status === "completed" ? "status done" : "status skip";
      card.card.dataset.finished = "1";
      card.card.classList.remove("active");
      card.buffer = response.text || "";
      try { card.body.innerHTML = renderMarkdown(card.buffer); highlightMarkdown(card.body); }
      catch (error) { card.body.textContent = card.buffer; }
      if (!card.buffer) card.body.textContent = "(no visible answer)";
      const elapsed = response.elapsed != null ? response.elapsed.toFixed(1) + "s" : "elapsed unknown";
      const tokens = response.tokens != null ? response.tokens + " tokens" : "tokens unknown";
      card.meta.textContent = "R" + response.round + " · " + response.status + " · " + elapsed + " · " + tokens;
      renderCitations(response.member_id, response.citations, evt.session_id);
    });
    const st = evt.status || "unknown";
    const answerJump = document.getElementById("read-answer");
    if (answerJump) answerJump.hidden = false;
    renderAnswerOutcome(st, evt.citation_responses || arbiterResponses, evt.session_id);
    const participation = evt.participation;
    savedCouncilShown = true;
    if (participation) renderCouncilRuntime(participation, true);
    renderDissent(st, evt.metric_status, participation?.dissent?.fault_line || window._faultLine,
      participation?.dissent?.assessed);
    setRunning(false);
    setFeedback(st === "completed" ? "" : "Session " + st + (evt.error_code ? " · " + evt.error_code : "") + ". Partial output is shown where available.");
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
      try { cme.body.innerHTML = renderMarkdown(mtext); highlightMarkdown(cme.body); }
      catch (e) { cme.body.textContent = mtext; }
    }
    const mElapsed = evt.elapsed != null ? evt.elapsed.toFixed(1) + "s" : "elapsed unknown";
    const mTokens = evt.tokens != null ? evt.tokens + " tokens" : "tokens unknown";
    cme.meta.textContent = "R" + (evt.round || 1) + " · " + mst + " · " +
      mElapsed + " · " + mTokens + (evt.error_code ? " · " + evt.error_code : "");
    if (evt.tokens != null) window._sessTokens = (window._sessTokens || 0) + evt.tokens;
    renderCitations(evt.member, evt.citations, window._currentSessionId);
    rememberArbiterResponse({member_id:evt.member, round:evt.round || 1, status:mst, text:mtext, citations:evt.citations});
    answerFor(evt.member, mtext, evt.citations, window._currentSessionId, mst);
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
    rememberArbiterResponse({member_id:evt.member, round:evt.round || 1, status:"running", text:"", citations:null});
    renderCitations(evt.member, window._sourceCount ? {status:"pending", resolved_count:0, invalid_count:0, items:[]} : null, window._currentSessionId);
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
    rememberArbiterResponse({member_id:evt.member, round:evt.round || 1, status:"running", text:c.buffer});
    try {
      c.body.innerHTML = renderMarkdown(c.buffer);
      highlightMarkdown(c.body);
    } catch (e) {
      c.body.textContent = c.buffer;
    }
    answerFor(evt.member, c.buffer, null, window._currentSessionId, "streaming");
  } else if (evt.type === "thinking") {
    c.think.style.display = "block";
    c.think.textContent += evt.text;
  } else if (evt.type === "done") {
    renderCitations(evt.member, evt.citations, window._currentSessionId);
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
    rememberArbiterResponse({member_id:evt.member, round:evt.round || 1, status:evt.status || "completed", text:c.buffer, citations:evt.citations});
    answerFor(evt.member, c.buffer, evt.citations, window._currentSessionId, dStatus === "done" ? "available" : dStatus);
  } else if (evt.type === "error") {
    c.body.textContent = evt.error;
    c.status.textContent = "error";
  }
}

// A background run can be reopened from ?session=<id> alone: the id is not a
// capability, so it is safe to keep in the URL and reload. Poll, never re-queue.
(function reopenBackgroundFromUrl() {
  const sid = new URLSearchParams(location.search).get("session");
  // The id becomes a path segment in authenticated requests: "../../quota?x=" reached
  // another endpoint with the capability header. Accept only the shape of an id.
  if (!sid || !/^[A-Za-z0-9_-]{1,64}$/.test(sid)) return;
  rememberSession(sid);
  setControlsDisabled(true);
  observingBackground = true;
  backgroundSessionKnown = true;
  setRunning(true, true);
  setPhase("loading session " + sid);
  const generation = ++displayGeneration;
  window._reopenPromise = pollBackground(sid, generation).finally(() => {
    if (generation === displayGeneration) {
      setControlsDisabled(false); setRunning(false);
      observingBackground = false; backgroundSessionKnown = false;
    }
  });
})();
