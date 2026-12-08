"""Read-only evidence views and explicit retention controls over stored records."""

import html
import json
from urllib.parse import quote, urlencode

from fastapi import HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import Field

from agora.retention import POLICY, RetentionError
from agora.security import StrictRequest, parse_request
from agora.ui import _page
from agora.citations import passage_url, resolve_span


def escape(value):
    return html.escape(str(value) if value is not None else "unavailable", quote=True)


def pre(value):
    return "<pre>" + escape(value) + "</pre>"


def json_details(label, value):
    return (
        "<details><summary>"
        + escape(label)
        + "</summary>"
        + pre(json.dumps(value, ensure_ascii=False, indent=2))
        + "</details>"
    )


def citation_html(report, session_id):
    body = (
        '<div class="citation-check"><p>Citation check: <strong>'
        + escape(report["status"])
        + "</strong> · "
        + str(report["resolved_count"])
        + " resolved · "
        + str(report["invalid_count"])
        + " invalid</p>"
    )
    body += "<p>Mechanical passage resolution only. Claim support, citation coverage and factual truth are unchecked.</p>"
    for item in report["items"]:
        if item["status"] == "resolved":
            body += (
                '<details><summary><a class="source-reference" href="'
                + escape(passage_url(session_id, item))
                + '">'
                + escape(item["source_name"])
                + " L"
                + str(item["start_line"])
                + "–L"
                + str(item["end_line"])
                + "</a> · resolved</summary>"
            )
            body += (
                pre(item["quote"])
                + "<p>SHA256: "
                + item["source_sha256"]
                + "</p></details>"
            )
        else:
            body += (
                "<p>Invalid reference: "
                + escape(item["status"])
                + "</p>"
                + pre(item["marker"])
            )
    if report["limit_exceeded"]:
        body += "<p>Reference limit exceeded; additional markers were not checked.</p>"
    return body + "</div>"


def evidence_html(data, summary):
    """Exact stored quotes are displayed as text, never promoted to verified facts."""
    sid = quote(data["id"], safe="")
    body = '<nav><a href="/sessions">History</a> · <a href="/retention">Retention &amp; trash</a> · '
    body += f'<a href="/?session={sid}">Replay</a> · <a href="/api/sessions/{sid}/export.md">Export</a></nav>'
    body += "<h2>Question</h2>" + pre(data["question"])
    body += (
        "<h2>Attached sources</h2><p>Source state: "
        + escape(data["source_status"])
        + ". Source material is untrusted and has not been independently verified.</p>"
    )
    for source in data["sources"]:
        body += (
            '<section id="'
            + escape(source["id"])
            + '"><h3>'
            + escape(source["name"])
            + "</h3>"
        )
        body += (
            "<p>"
            + escape(source["id"])
            + " · SHA256: "
            + source["sha256"]
            + " · "
            + str(source["bytes"])
            + " bytes · "
            + str(source["lines"])
            + " lines</p>"
        )
        body += (
            "<details><summary>Source text (exact normalized input)</summary>"
            + pre(source["text"])
            + "</details></section>"
        )
    body += (
        "<p>Run state: "
        + escape(data["status"])
        + ". Stored model output is unverified. "
    )
    body += "Quotes below are exact recorded text, not independently checked evidence or external source citations. No new model calls are made.</p>"
    body += "<h2>Quoted member responses</h2>"
    for response in data["responses"]:
        body += (
            '<section id="response-'
            + str(response["id"])
            + '"><h3>'
            + escape(response["member_name"])
        )
        body += (
            " · Round "
            + str(response["round"])
            + "</h3><p>"
            + escape(response["member_id"])
        )
        body += (
            " · "
            + escape(response["status"])
            + " · "
            + escape(response["answer_kind"])
            + "</p>"
        )
        body += (
            "<blockquote>"
            + pre(response["text"] or "[No visible answer recorded]")
            + "</blockquote></section>"
        )
        body += citation_html(response["citations"], data["id"])
    if not data["responses"]:
        body += "<p>No member responses recorded.</p>"
    body += "<h2>Model interpretation &amp; disagreement</h2>"
    body += "<p>The convergence judge's interpretation may be incomplete or wrong; disagreement is not inferred from vote counts.</p>"
    body += (
        "<p>Metric state: "
        + escape(data["metric_status"])
        + ". Agreement before / after: "
    )
    body += (
        escape(data["agreement_before"])
        + " / "
        + escape(data["agreement_after"])
        + "</p>"
    )
    participation = data["participation"]
    if not participation["dissent"]["assessed"]:
        body += "<p>Dissent unassessed for the full run.</p>"
    body += "<h3>Judge-reported fault line</h3>" + pre(
        data["fault_line"] or "Unavailable — no recorded fault line"
    )
    body += "<h3>Peer ballot rationales</h3><p>Peer preferences are model judgments, not factual validation. Human feedback is separate.</p>"
    for vote in summary["votes"]:
        if vote.get("voter_id") == "human":
            continue
        body += (
            "<h4>"
            + escape(vote["voter_id"])
            + " → "
            + escape(vote["voted_for_id"])
            + "</h4>"
            + pre(vote.get("reason") or "No rationale recorded")
        )
    body += json_details(
        "Canonical ballot summary (includes missing and historical ballots)", summary
    )
    body += "<h2>Uncertainty &amp; limits</h2><p>Missing output, failed calls and unrecorded historical metadata are not evidence of agreement. "
    body += "Recorded tokens are a subtotal, not a provider bill. Hashes identify content; they are not authenticity signatures and cannot freeze remote model weights.</p>"
    body += (
        "<p>Estimated calls: "
        + str(data["usage"]["estimated_calls"])
        + "; unknown calls: "
        + str(data["usage"]["unknown_calls"])
        + ".</p>"
    )
    body += (
        "<h2>Run provenance</h2><p>Snapshot state: "
        + escape(data["provenance"]["status"])
        + "</p>"
    )
    profile = participation["profile"] or {}
    profile_name = {
        "standard": "Standard council",
        "free_walkthrough": "Free walkthrough",
    }.get(profile.get("id"), "Unknown council profile")
    execution = {
        "injected_client": "Injected client",
        "configured_providers": "Live provider mode",
    }.get(profile.get("execution"), "")
    body += "<p>" + escape(" · ".join(filter(None, (
        profile_name, participation["mode"], execution,
    )))) + "</p>"
    body += json_details("Admission snapshot and policy", data["provenance"])
    if participation["refusals"]:
        body += "<h2>Pre-inference refusals</h2><ul>"
        for refusal in participation["refusals"]:
            body += "<li>" + escape(" · ".join((
                refusal["phase"], refusal["member_id"], refusal["provider"],
                refusal["model"], refusal["message"], "Inference skipped",
            ))) + "</li>"
        body += "</ul>"
    body += "<h2>Per-phase request provenance</h2>"
    if not participation["records_submissions"]:
        body += "<p>Historical ledger entries may include checks performed before inference. The submission count is unknown.</p>"
    elif not participation["attempt_capture_known"]:
        body += "<p>The ledger may omit an unfinished request. The final submission count is unknown.</p>"
    body += "<p>Expand each recorded attempt to inspect its stored model inputs. Images are digest-only.</p>"
    for call in data["usage"]["ledger"]:
        state = call["request_status"]
        label = " · ".join(
            label + ": " + str(call.get(key) or "unavailable")
            for label, key in (
                ("Phase", "phase"),
                ("Member", "member_id"),
                ("Provider", "provider"),
                ("Model", "model"),
                ("Attempt", "attempt"),
                ("Outcome", "outcome"),
            )
        )
        body += json_details(label + " · " + state, {**call, "snapshot_status": state})
    if not data["usage"]["ledger"]:
        attempts = ("0 inference attempts submitted." if participation["attempt_capture_known"]
                    else "No per-call provenance recorded. Submitted inference attempts unknown.")
        body += "<p>" + attempts + "</p>"
    return _page(
        "Agora — Decision record", "Decision record", "Evidence &amp; dissent", body
    )


class RetentionRequest(StrictRequest):
    action: str = Field(pattern="^(trash|restore)$")
    preview_token: str = Field(min_length=1, max_length=100)
    confirmation: str = Field(min_length=1, max_length=300)


def register_record_routes(app, runtime):
    @app.get("/sessions/{session_id}/sources/{source_id}", response_class=HTMLResponse)
    async def source_passage(
        session_id: str,
        source_id: str,
        start: int = Query(..., ge=1, le=16385),
        end: int = Query(..., ge=1, le=16385),
    ):
        data = runtime.store.db_get_session(session_id)
        if data is None:
            raise HTTPException(404, "session not found")
        if data["source_status"] != "captured":
            raise HTTPException(409, "source record unavailable")
        span = resolve_span(data["sources"], source_id, start, end)
        if span["status"] != "resolved":
            raise HTTPException(
                404 if span["status"] == "unknown_source" else 422, span["status"]
            )
        body = (
            '<a href="/sessions/'
            + quote(session_id, safe="")
            + "/record#"
            + source_id
            + '">Full source in decision record</a>'
        )
        body += (
            "<h2>"
            + escape(span["source_name"])
            + " · L"
            + str(start)
            + "–L"
            + str(end)
            + "</h2>"
        )
        body += "<p>Exact normalized source passage. Existence is checked; claim support and factual truth are unchecked.</p>"
        body += '<ol start="' + str(start) + '" class="source-lines">'
        for line in span["quote"].split("\n"):
            body += "<li><pre>" + escape(line) + "</pre></li>"
        body += (
            "</ol><p>Source ID: "
            + source_id
            + "</p><p>SHA256: "
            + span["source_sha256"]
            + "</p>"
        )
        return _page(
            "Agora — Source passage", "Source reference", "Source passage", body
        )

    @app.exception_handler(RetentionError)
    async def retention_error(request: Request, exc: RetentionError):

        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    @app.get("/sessions/{session_id}/record", response_class=HTMLResponse)
    async def record_page(session_id: str):
        data = runtime.store.db_get_session(session_id)
        summary = runtime.store.db_vote_summary(session_id)
        if data is None or summary is None:
            raise HTTPException(404, "session not found")
        return evidence_html(data, summary)

    @app.get("/api/retention")
    async def retention_policy():
        return POLICY

    @app.get("/retention", response_class=HTMLResponse)
    async def retention_page(
        trashed: bool = False,
        older_than_days: int = Query(0, ge=0, le=36500),
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=100000),
    ):
        page = runtime.store.db_retention_records(
            trashed=trashed,
            older_than_days=older_than_days,
            limit=limit,
            offset=offset,
        )
        body = '<nav><a href="/sessions">History</a> · <a href="/retention">Finished sessions</a> · <a href="/retention?trashed=true">Trash</a></nav>'
        body += (
            "<p>"
            + escape(POLICY["description"])
            + " Usage totals include trash. This is not secure erasure.</p>"
        )
        body += (
            '<form action="/retention" method="get"><label>Minimum age in days (preview only)<input type="number" name="older_than_days" min="0" max="36500" value="'
            + str(older_than_days)
            + '"></label>'
        )
        body += (
            '<input type="hidden" name="trashed" value="'
            + str(trashed).lower()
            + '"><button>Filter</button></form>'
        )
        body += (
            "<p>"
            + str(page["total"])
            + " matching sessions. Active runs are excluded.</p>"
        )
        action = "restore" if trashed else "trash"
        body += "<table><tr><th>Question</th><th>State</th><th>Action</th></tr>"
        for item in page["items"]:
            body += (
                "<tr><td>"
                + escape(item["question"])
                + "</td><td>"
                + escape(item["status"])
                + "</td><td>"
            )
            body += (
                '<button type="button" data-retention-id="'
                + escape(item["id"])
                + '" data-action="'
                + action
                + '">Preview '
                + action
                + "</button></td></tr>"
            )
        body += "</table>"
        filters = {
            "trashed": str(trashed).lower(),
            "older_than_days": older_than_days,
            "limit": limit,
        }
        for label, next_offset in [("Previous", max(0, offset - limit))] * bool(
            offset
        ) + [("Next", offset + limit)] * page["has_more"]:
            body += (
                '<a href="/retention?'
                + escape(urlencode({**filters, "offset": next_offset}))
                + '">'
                + label
                + "</a> "
            )
        body += '<section id="retention-preview" hidden><h2>Review change</h2><pre id="preview-description"></pre><form id="retention-confirm"><label id="confirmation-label">Type the confirmation<input id="retention-confirmation" autocomplete="off" required></label><button>Confirm change</button><button id="cancel-preview" type="button">Cancel</button></form></section><p id="retention-status" role="status" aria-live="polite"></p><script src="/static/records.js" defer></script>'
        return _page(
            "Agora — Retention",
            "History management",
            "Trash" if trashed else "Retention",
            body,
        )

    @app.get("/api/sessions/{session_id}/retention-preview")
    async def retention_preview(
        session_id: str, action: str = Query(pattern="^(trash|restore)$")
    ):
        return runtime.store.db_retention_preview(
            app.state.local_capability, session_id, action
        )

    @app.post("/api/sessions/{session_id}/retention")
    async def change_retention(session_id: str, request: Request):
        body = await parse_request(request, RetentionRequest)
        handle = runtime.ASYNC_TASKS.get(session_id)
        if handle and not handle["task"].done():
            raise HTTPException(409, "session is still active")
        return runtime.store.db_apply_retention(
            app.state.local_capability,
            session_id,
            body.action,
            body.preview_token,
            body.confirmation,
        )
