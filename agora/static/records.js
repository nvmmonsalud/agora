"use strict";
// A fresh capability header is required for every confirmed visibility change.
let pendingPreview = null;
let previewGeneration = 0;
let applying = false;
const status = document.getElementById("retention-status");
const panel = document.getElementById("retention-preview");
function clearPreview() {
  previewGeneration++;
  pendingPreview = null;
  panel.hidden = true;
  document.getElementById("retention-confirmation").value = "";
}
async function localFetch(url, options = {}) {
  const bootstrap = await fetch("/api/local-capability", {headers: {"X-Agora-Bootstrap": "1"}});
  if (!bootstrap.ok) throw new Error("Local authorization unavailable. Reload this page.");
  const capability = (await bootstrap.json()).token;
  const response = await fetch(url, {...options, headers: {"X-Agora-Capability": capability, "Content-Type": "application/json"}});
  if (!response.ok) throw new Error(response.status === 409 ? "Record changed or preview expired. Request a fresh preview." : "Request failed. Reload and try again.");
  return response.json();
}
document.querySelectorAll("button[data-retention-id]").forEach(button => {
  button.addEventListener("click", async () => {
    if (applying) return;
    clearPreview();
    const generation = previewGeneration;
    status.textContent = "Loading preview…";
    try {
      const item = await localFetch("/api/sessions/" + encodeURIComponent(button.dataset.retentionId) + "/retention-preview?action=" + button.dataset.action);
      if (generation !== previewGeneration) return;
      pendingPreview = item;
      document.getElementById("preview-description").textContent = item.question + "\n" + JSON.stringify(item.counts) + "\n" + item.policy.description + "\nType: " + item.confirmation;
      panel.hidden = false;
      document.getElementById("retention-confirmation").focus();
      status.textContent = "Preview ready. No records have changed.";
    } catch (error) { if (generation === previewGeneration) status.textContent = error.message; }
  });
});
document.getElementById("cancel-preview").addEventListener("click", () => {
  if (applying) return;
  clearPreview();
  status.textContent = "Cancelled. No records have changed.";
});
document.getElementById("retention-confirm").addEventListener("submit", async event => {
  event.preventDefault();
  if (applying) return;
  const item = pendingPreview;
  if (!item) return;
  const confirmation = document.getElementById("retention-confirmation").value;
  if (confirmation !== item.confirmation) { status.textContent = "Type the exact confirmation shown above."; return; }
  const generation = previewGeneration;
  applying = true;
  const buttons = document.querySelectorAll('button');
  buttons.forEach(button => { button.disabled = true; });
  status.textContent = "Applying confirmed change…";
  try {
    await localFetch("/api/sessions/" + encodeURIComponent(item.id) + "/retention", {method: "POST", body: JSON.stringify({action:item.action, preview_token:item.preview_token, confirmation})});
    location.reload();
  } catch (error) {
    if (generation === previewGeneration) { clearPreview(); status.textContent = error.message; }
  } finally { applying = false; buttons.forEach(button => { button.disabled = false; }); }
});
