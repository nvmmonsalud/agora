"use strict";
(() => {
  const form = document.getElementById("worksheet-form");
  const status = document.getElementById("worksheet-status");
  const rows = document.getElementById("worksheet-rows");
  const decision = document.getElementById("worksheet-decision");
  const add = document.getElementById("worksheet-add");
  const base = "/api/sessions/" + encodeURIComponent(form.dataset.sessionId) + "/worksheet";
  let data = null;
  let busy = false;
  let serial = 0;

  async function request(options = {}) {
    const bootstrap = await fetch("/api/local-capability", {headers: {"X-Agora-Bootstrap": "1"}});
    if (!bootstrap.ok) throw new Error("Local authorization unavailable. Open the Council page and try again.");
    const token = (await bootstrap.json()).token;
    const response = await fetch(base, {...options, headers: {"Content-Type": "application/json", "X-Agora-Capability": token}});
    if (!response.ok) {
      if (response.status === 409) throw new Error("The worksheet or session changed. Your edits remain here. Copy them before reopening this page to compare the saved revision.");
      if (response.status === 422) throw new Error("Check each entry: use a valid source and exact line range (up to 20 lines / 4096 bytes). Supported or qualified reviews need evidence; qualified reviews also need a qualification. Your edits remain here.");
      if (response.status === 413) throw new Error("This worksheet exceeds 64 KiB. Shorten your entries before saving. Your edits remain here.");
      throw new Error("Could not load or save the worksheet. Your edits remain here. The session may be in trash; reopen Sessions to check.");
    }
    return response.json();
  }

  function element(tag, text, className) {
    const item = document.createElement(tag);
    if (text !== undefined) item.textContent = text;
    if (className) item.className = className;
    return item;
  }

  function field(container, name, title, tag, value, options) {
    const id = "worksheet-field-" + (++serial);
    const label = element("label", title);
    label.htmlFor = id;
    const input = element(tag);
    input.id = id;
    input.dataset.field = name;
    if (tag === "select") {
      options.forEach(([key, title]) => {
        const option = element("option", title);
        option.value = key;
        input.append(option);
      });
    }
    input.value = value ?? "";
    if (tag === "textarea") {
      input.rows = 3;
      input.maxLength = 4000;
    }
    if (name === "label") input.maxLength = 120;
    if (["label", "statement"].includes(name)) input.required = true;
    if (["start_line", "end_line"].includes(name)) {
      input.type = "number";
      input.min = "1";
      input.max = "16385";
      input.step = "1";
    }
    const group = element("div", undefined, "worksheet-field");
    group.append(label, input);
    container.append(group);
    return input;
  }

  function updateAvailability() {
    form.querySelectorAll("input, select, textarea, button").forEach(control => { control.disabled = busy || !data.editable; });
    add.disabled = busy || !data.editable || rows.children.length >= 20;
  }

  function entry(row = {}) {
    const panel = element("fieldset", undefined, "worksheet-row");
    panel.append(element("legend", "Reader entry"));
    const kind = field(panel, "kind", "Entry type", "select", row.kind || "claim", [["claim", "Claim"], ["value", "Value"]]);
    field(panel, "label", "Field label", "input", row.label);
    field(panel, "statement", "Your claim or value", "textarea", row.statement);
    const sourceOptions = [["", "No linked evidence"], ...data.sources.map(item => [item.id, item.name])];
    if (row.source_id && !data.sources.some(item => item.id === row.source_id)) sourceOptions.push([row.source_id, "Unavailable recorded source"]);
    const source = field(panel, "source_id", "Stored source", "select", row.source_id || "", sourceOptions);
    const range = element("div", undefined, "worksheet-range");
    const start = field(range, "start_line", "First line", "input", row.start_line || 1);
    const end = field(range, "end_line", "Last line (inclusive)", "input", row.end_line || 1);
    panel.append(range);
    const passage = element("div", undefined, "worksheet-passage");
    panel.append(passage);
    function preview(saved = null) {
      passage.replaceChildren();
      const chosen = data.sources.find(item => item.id === source.value);
      const first = Number(start.value), last = Number(end.value);
      if (!chosen) {
        passage.append(element("p", source.value ? "Stored evidence is unavailable. Review declarations remain your own; no valid passage is available." : "No linked evidence. This entry is your own note."));
        return;
      }
      const lines = chosen.text.split("\n");
      const text = lines.slice(first - 1, last).join("\n");
      if (!Number.isInteger(first) || !Number.isInteger(last) || first < 1 || last < first || last > lines.length || last - first + 1 > 20 || new TextEncoder().encode(text).length > 4096) {
        passage.append(element("p", "Choose an existing inclusive span of at most 20 lines and 4096 bytes. Nothing is truncated."));
        return;
      }
      passage.append(element("p", saved ? "Exact stored passage. Location checked; support and truth unchecked." : "Passage preview. Saving checks these exact lines against stored evidence."));
      passage.append(element("pre", saved ? saved.quote : text));
      const link = element("a", "Read source passage");
      link.href = "/sessions/" + encodeURIComponent(data.session_id) + "/sources/" + encodeURIComponent(chosen.id) + "?start=" + first + "&end=" + last;
      passage.append(link);
    }
    [source, start, end].forEach(input => input.addEventListener("input", () => preview()));
    preview(row.passage);
    field(panel, "qualification", "Qualification or missing information", "textarea", row.qualification);
    field(panel, "review_status", "Your review status", "select", row.review_status || "unreviewed", [["unreviewed", "Unreviewed"], ["supported", "Supported — reader judgment"], ["qualified", "Qualified — reader judgment"], ["unsupported", "Unsupported — reader judgment"]]);
    const remove = element("button", "Remove entry");
    remove.type = "button";
    remove.addEventListener("click", () => { panel.remove(); updateAvailability(); status.textContent = "Entry removed from your draft. Save to keep this change."; });
    panel.append(remove);
    rows.append(panel);
    return kind;
  }

  function render(value) {
    data = value;
    decision.value = data.decision;
    rows.replaceChildren();
    data.rows.forEach(row => entry(row));
    const sources = document.getElementById("worksheet-sources");
    sources.replaceChildren();
    document.getElementById("worksheet-source-status").textContent = "Source state: " + data.source_status + ". Lines below use the exact stored normalized text, including blank lines. Sources are untrusted data.";
    data.sources.forEach(source => {
      const details = element("details");
      details.append(element("summary", source.name + " · " + source.lines + " lines"));
      details.append(element("pre", source.text.split("\n").map((line, index) => (index + 1) + "  " + line).join("\n")));
      sources.append(details);
    });
    form.hidden = false;
    updateAvailability();
  }

  add.addEventListener("click", () => {
    if (busy || !data.editable || rows.children.length >= 20) return;
    entry().focus();
    updateAvailability();
    status.textContent = "New entry in your draft. Save to keep your changes.";
  });
  form.addEventListener("input", () => { if (!busy) status.textContent = "Unsaved edits. Source links check location only; review status is your own judgment."; });
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (busy || !data.editable) return;
    const entries = Array.from(rows.children).map(panel => {
      const value = {};
      panel.querySelectorAll("[data-field]").forEach(input => { value[input.dataset.field] = input.value; });
      if (value.source_id) {
        value.start_line = Number(value.start_line);
        value.end_line = Number(value.end_line);
      } else {
        value.source_id = value.start_line = value.end_line = null;
      }
      return value;
    });
    const body = {version: data.version, decision: decision.value, rows: entries};
    busy = true;
    updateAvailability();
    status.textContent = "Saving your worksheet…";
    try {
      render(await request({method: "PUT", body: JSON.stringify(body)}));
      status.textContent = "Saved revision " + data.version + ". Review declarations are yours; support and truth remain unchecked by Agora.";
    } catch (error) { status.textContent = error.message; }
    finally { busy = false; updateAvailability(); }
  });
  request().then(value => {
    render(value);
    status.textContent = "Revision " + data.version + (data.editable ? ". Edit your own notes below, then save." : ". This session is still active. Wait for it to finish, then reopen this page to edit.");
  }).catch(error => { status.textContent = error.message; });
})();
