"""Reader-authored decision notes and exact stored-source links; no inference."""
from html import escape
from typing import Literal
from urllib.parse import quote

from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from pydantic import Field, ValidationError, model_validator

from agora.citations import passage_url, resolve_span
from agora.security import StrictRequest, parse_request
from agora.ui import _page

MAX_WORKSHEET_BYTES = 65536


class WorksheetError(Exception):
    def __init__(self, status_code, detail):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


class WorksheetRow(StrictRequest):
    kind: Literal["claim", "value"] = "claim"
    label: str = Field(min_length=1, max_length=120)
    statement: str = Field(min_length=1, max_length=4000)
    qualification: str = Field(default="", max_length=4000)
    review_status: Literal["unreviewed", "supported", "qualified", "unsupported"] = "unreviewed"
    source_id: str | None = Field(default=None, pattern=r"^src_[0-9a-f]{16}$")
    start_line: int | None = Field(default=None, ge=1, le=16385)
    end_line: int | None = Field(default=None, ge=1, le=16385)

    @model_validator(mode="after")
    def coherent_evidence(self):
        linked = self.source_id is not None
        if linked != (self.start_line is not None) or linked != (self.end_line is not None):
            raise ValueError("source and both line numbers are required together")
        if self.review_status in {"supported", "qualified"} and not linked:
            raise ValueError("supported/qualified reader review requires a source passage")
        if self.review_status == "qualified" and not self.qualification:
            raise ValueError("qualified reader review requires a qualification")
        return self


class WorksheetUpdate(StrictRequest):
    version: int = Field(ge=0, le=2147483647)
    decision: str = Field(default="", max_length=4000)
    rows: list[WorksheetRow] = Field(default_factory=list, max_length=20)


def project_rows(rows, sources, source_status, *, validate=False):
    """Derive every quote on the server from the provenance-bound session inputs."""
    result = []
    for row in rows:
        value = row.model_dump()
        passage = None
        status = "unlinked"
        if row.source_id is not None:
            span = resolve_span(sources, row.source_id, row.start_line, row.end_line) if source_status == "captured" else {"status": "unavailable"}
            status = span["status"]
            if status == "resolved":
                passage = span
            elif validate:
                raise WorksheetError(422, "source passage unavailable or outside the allowed line/byte range")
        result.append({**value, "passage": passage, "evidence_status": status})
    return result


def read_document(raw):
    try:
        if len(raw.encode("utf-8")) > MAX_WORKSHEET_BYTES:
            raise ValueError("oversized record")
        return WorksheetUpdate.model_validate_json(raw)
    except (ValueError, TypeError, ValidationError):
        raise WorksheetError(409, "stored worksheet is invalid; no changes applied") from None


def worksheet_markdown(data):
    def literal(value):
        return "\n".join("    " + line for line in str(value).split("\n")) + "\n"

    parts = ["# Decision worksheet\n", "Reader-authored notes and review declarations. Claim support and truth are not verified by Agora.\n",
             f"Revision: {data['version']} · Session status: {data['session_status']}\n", "## Question\n", literal(data["question"]),
             "## Reader decision / next step\n", literal(data["decision"] or "Not recorded."),
             "Source state: " + data["source_status"] + ". Attached source material is untrusted.\n"]
    for index, row in enumerate(data["rows"], 1):
        parts += [f"## Entry {index} ({row['kind']})\n", "Field label:\n", literal(row["label"]), "Claim or value:\n", literal(row["statement"]),
                  "Qualification:\n", literal(row["qualification"] or "Not recorded."), "Reader review: " + row["review_status"] + "\n"]
        span = row["passage"]
        if span:
            parts += ["Source:\n", literal(span["source_name"]),
                      f"{span['source_id']} · L{span['start_line']}–L{span['end_line']} · SHA256 {span['source_sha256']}\n",
                      "[Exact stored passage](" + passage_url(data["session_id"], span) + ")\n", literal(span["quote"])]
        else:
            parts.append("Evidence: " + row["evidence_status"] + ". No resolved source passage.\n")
    if not data["rows"]:
        parts.append("No reader entries recorded.\n")
    return "\n".join(parts)


def worksheet_html(session_id, question):
    sid = quote(session_id, safe="")
    body = '<p><a href="/?session=' + sid + '">Read council answer</a> · <a href="/sessions/' + sid + '/record">Decision record</a> · <a href="/sessions/' + sid + '/worksheet.md">Export worksheet Markdown</a></p>'
    body += '<p class="page-intro">Record your own claims, values, qualifications and review. Source links identify exact stored passages; they do not verify support or truth. Saving makes no model calls.</p>'
    body += '<h2>Question</h2><pre>' + escape(question) + '</pre>'
    body += '<p id="worksheet-status" role="status" aria-live="polite">Loading worksheet…</p>'
    body += '<form id="worksheet-form" data-session-id="' + escape(session_id, quote=True) + '" hidden><label for="worksheet-decision">Your decision or next step</label><textarea id="worksheet-decision" maxlength="4000" rows="3"></textarea><div id="worksheet-rows"></div><div class="worksheet-actions"><button type="button" id="worksheet-add">Add entry</button><button type="submit" id="worksheet-save">Save worksheet</button></div></form>'
    body += '<section aria-labelledby="worksheet-sources-heading"><h2 id="worksheet-sources-heading">Stored source passages</h2><p id="worksheet-source-status"></p><div id="worksheet-sources"></div></section><script src="/static/worksheet.js" defer></script>'
    return _page("Agora — Decision worksheet", "Reader workspace", "Decision worksheet", body).replace('</head>', '<link rel="stylesheet" href="/static/worksheet.css"></head>')


def register_worksheet_routes(app, runtime):
    def read(session_id):
        try:
            return runtime.store.db_get_worksheet(session_id)
        except WorksheetError as exc:
            raise HTTPException(exc.status_code, exc.detail) from None

    @app.get("/api/sessions/{session_id}/worksheet")
    async def get_worksheet(session_id: str):
        return read(session_id)

    @app.put("/api/sessions/{session_id}/worksheet")
    async def save_worksheet(session_id: str, request: Request):
        if len(await request.body()) > MAX_WORKSHEET_BYTES:
            raise HTTPException(413, "worksheet exceeds 64 KiB")
        body = await parse_request(request, WorksheetUpdate)
        try:
            return runtime.store.db_save_worksheet(session_id, body)
        except WorksheetError as exc:
            raise HTTPException(exc.status_code, exc.detail) from None

    @app.get("/sessions/{session_id}/worksheet", response_class=HTMLResponse)
    async def edit_worksheet(session_id: str):
        data = read(session_id)
        return worksheet_html(session_id, data["question"])

    @app.get("/sessions/{session_id}/worksheet.md")
    async def export_worksheet(session_id: str):
        return Response(worksheet_markdown(read(session_id)), media_type="text/markdown",
                        headers={"Content-Disposition": 'attachment; filename="agora-worksheet.md"'})
