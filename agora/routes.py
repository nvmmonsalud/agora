"""HTTP route registration over an explicit council runtime."""

import asyncio
import html
import json
import re
import threading
import uuid
from urllib.parse import quote, urlencode

from fastapi import HTTPException, Request, Query
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse

from agora.catalog import COUNCIL
from agora.citations import markdown_literal, markdown_quote, markdown_report
from agora.pdf import (
    MAX_PDF_BASE64_CHARS,
    MAX_PDF_BYTES,
    PdfImportError,
    PdfPreviewRequest,
    extract_pdf_text,
)
from agora.security import (
    COOKIE_NAME,
    CouncilRequest,
    UploadRequest,
    VoteRequest,
    parse_request,
)
from agora.storage import BallotError
from agora.ui import HTML, STATS_HTML, render_sessions
from agora.worksheet import WorksheetError, worksheet_markdown
from templates import TEMPLATES, resolve_members

_MD_ESCAPE = re.compile(r"([\\`*_\[\]<>#|])")
_PDF_PREVIEW_SLOTS = threading.BoundedSemaphore(2)


def _md_text(value):
    """Inline Markdown: one line, no structural characters, no HTML entities."""
    return _MD_ESCAPE.sub(r"\\\1", re.sub(r"\s+", " ", str(value)).strip())


def register_routes(app, runtime):
    @app.exception_handler(BallotError)
    @app.exception_handler(HTTPException)
    async def request_error_response(request: Request, exc: HTTPException):
        payload = exc.detail if isinstance(exc.detail, dict) else {"detail": exc.detail}
        return JSONResponse(payload, status_code=exc.status_code, headers=exc.headers)

    @app.get("/", response_class=HTMLResponse)
    async def root():
        if runtime.text_only or getattr(app.state, "text_only", False):
            return HTML.replace('id="imgBtn"', 'id="imgBtn" disabled').replace(
                '>Add image</button>', '>Text-only council</button>'
            )
        return HTML

    @app.get("/api/local-capability")
    async def local_capability(request: Request):
        response = JSONResponse({"token": request.app.state.local_capability})
        response.set_cookie(
            COOKIE_NAME,
            request.app.state.local_capability,
            httponly=True,
            samesite="strict",
            path="/",
        )
        return response

    @app.get("/health")
    async def health():
        return {"status": "ok", "council_size": len(COUNCIL)}

    @app.post("/api/sources/pdf/preview")
    async def preview_pdf_source(request: Request):
        """Extract a small PDF for explicit client-side review; never store its bytes."""
        body = await parse_request(request, PdfPreviewRequest)
        # Do not queue unbounded decompression work. The body and encoded length have
        # already been bounded by middleware and the strict schema before taking a slot.
        if len(body.data_base64) > MAX_PDF_BASE64_CHARS:
            raise HTTPException(413, "PDF exceeds the 16 KiB source limit")
        if not _PDF_PREVIEW_SLOTS.acquire(blocking=False):
            raise HTTPException(429, "PDF preview is busy; try again shortly")

        async def extract_and_release(data):
            try:
                return await asyncio.to_thread(extract_pdf_text, data)
            finally:
                _PDF_PREVIEW_SLOTS.release()

        try:
            data = body.decode()
        except ValueError as exc:
            _PDF_PREVIEW_SLOTS.release()
            raise HTTPException(413, str(exc)) from None

        extraction = asyncio.create_task(extract_and_release(data))
        try:
            result = await asyncio.shield(extraction)
        except asyncio.CancelledError:
            try:
                await extraction
            except Exception:
                pass
            raise
        except PdfImportError as exc:
            raise HTTPException(422, {"error": str(exc)}) from None
        text = result["text"]
        if len(text.encode("utf-8")) > MAX_PDF_BYTES:
            raise HTTPException(422, {"error": "extracted_text_too_large"})
        stem = body.filename[:-4]
        filename = (stem or "source") + ".txt"
        return {
            "name": body.filename,
            "filename": filename,
            "text": text,
            "page_count": result["page_count"],
            "page_lines": result["page_lines"],
        }

    @app.get("/stats", response_class=HTMLResponse)
    async def stats_page():
        stats = runtime.store.db_stats()
        member_rows = "\n".join(
            (
                f"<tr><td>{html.escape(m['name'])}</td><td class='num'>{m['calls']}</td><td class='num'>{m['tokens']:,}</td><td class='num'>{m['reasoning_tokens']:,}</td><td class='num'>{m['avg_elapsed']}s</td></tr>"
                for m in stats["by_member"]
            )
        )
        member_rows_html = (
            member_rows or "<tr><td colspan='5'>no sessions yet</td></tr>"
        )
        quota = runtime.store.db_quota_today()
        today_rows = (
            "\n".join(
                (
                    f"<tr><td>{html.escape(r['model'])}</td><td class='num'>{r['calls']}</td><td class='num'>{r['tokens']:,}</td></tr>"
                    for r in quota["by_model"]
                )
            )
            or "<tr><td colspan='3'>no calls recorded today</td></tr>"
        )
        return (
            STATS_HTML.replace("{total_sessions}", str(stats["total_sessions"]))
            .replace("{total_responses}", str(stats["total_responses"]))
            .replace("{unique_members}", str(len(stats["by_member"])))
            .replace("{estimated_responses}", str(stats["estimated_responses"]))
            .replace("{today_rows}", today_rows)
            .replace("{member_rows}", member_rows_html)
        )

    @app.get("/sessions", response_class=HTMLResponse)
    async def sessions_page(
        q: str = Query("", max_length=200),
        status: str | None = Query(None, max_length=32),
        template_id: str | None = Query(None, max_length=64),
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=100000),
    ):
        page = history_page(q, status or None, template_id or None, limit, offset)
        sessions = page["items"]
        import datetime

        rows = []
        for s in sessions:
            ts = datetime.datetime.fromtimestamp(s["created_at"]).strftime(
                "%Y-%m-%d %H:%M"
            )
            rows.append(
                f"<tr><td><a href='/?session={quote(s['id'], safe='')}'>{html.escape(s['id'][:8])}</a> <a href='/sessions/{quote(s['id'], safe='')}/record'>Record</a></td><td class='q'>{html.escape(s['question'])}</td><td>{html.escape(s['intent'] or '—')}</td><td>{html.escape(s['status'])}</td><td class='num'>{runtime._format_tokens(s['total_tokens'])}</td><td class='num'>{runtime._format_duration(s['elapsed_total'])}</td><td class='num'>{ts}</td></tr>"
            )
        rows_html = "\n".join(rows) or "<tr><td colspan='7'>no sessions yet</td></tr>"

        def field(name, value):
            return (
                "<label>"
                + {"q": "Search", "status": "State", "template_id": "Council"}[name]
                + ' <input name="'
                + name
                + '" value="'
                + html.escape(value or "", quote=True)
                + '"></label> '
            )

        def select(name, label, choices, current):
            current = current or ""
            if current and current not in dict(choices):
                choices = [(current, "Stored: " + current)] + choices
            options = '<option value="">All</option>'
            for value, text in choices:
                chosen = " selected" if value == current else ""
                options += (
                    '<option value="'
                    + html.escape(value, quote=True)
                    + '"'
                    + chosen
                    + ">"
                    + html.escape(text)
                    + "</option>"
                )
            return (
                "<label>"
                + label
                + ' <select name="'
                + name
                + '">'
                + options
                + "</select></label> "
            )

        states = [
            "queued",
            "running",
            "completed",
            "partial",
            "failed",
            "cancelled",
            "interrupted",
            "legacy_unverified",
        ]
        controls = '<form action="/sessions" method="get">' + field("q", q)
        controls += select(
            "status",
            "State",
            [(value, value.replace("_", " ").title()) for value in states],
            status,
        )
        controls += select(
            "template_id",
            "Council",
            [(item["id"], item["name"]) for item in TEMPLATES],
            template_id,
        )
        controls += (
            '<input type="hidden" name="limit" value="'
            + str(limit)
            + '"><button type="submit">Search</button> <a href="/sessions">Clear</a></form>'
        )
        filters = {
            "q": q,
            "status": status or "",
            "template_id": template_id or "",
            "limit": limit,
        }
        links = []
        if offset:
            previous = "/sessions?" + urlencode(
                {**filters, "offset": max(0, offset - limit)}
            )
            links.append(
                '<a href="' + html.escape(previous, quote=True) + '">Previous</a>'
            )
        if page["has_more"]:
            following = "/sessions?" + urlencode({**filters, "offset": offset + limit})
            links.append(
                '<a href="' + html.escape(following, quote=True) + '">Next</a>'
            )
        if page["truncated"]:
            links.append("Refine search to see additional matches")
        navigation = (
            "<p>"
            + str(page["total"])
            + " matching sessions · "
            + " · ".join(links)
            + "</p>"
        )
        return render_sessions(controls, rows_html, navigation)

    def history_page(q, status, template_id, limit, offset):
        try:
            return runtime.store.db_search_sessions(
                q=q, status=status, template_id=template_id, limit=limit, offset=offset
            )
        except ValueError:
            raise HTTPException(422, "invalid history query")

    @app.get("/api/search")
    async def search_text(
        q: str = Query("", max_length=200),
        limit: int = Query(25, ge=1, le=50),
        offset: int = Query(0, ge=0, le=10000),
    ):
        """Full-text search over questions and answers. Read-only; no provider, no writes.

        The query is data: db_search_text quotes it before it reaches FTS5, so operators
        typed into the box cannot rewrite the query. A control character is refused as a
        bad request rather than becoming a 500 out of FTS5.
        """
        if not q.strip():
            return JSONResponse({"error": "q is required"}, status_code=400)
        try:
            results = runtime.store.db_search_text(q, limit=limit, offset=offset)
        except ValueError as error:
            return JSONResponse({"error": str(error)}, status_code=400)
        return {
            "query": q,
            "limit": limit,
            "offset": offset,
            "engine": "fts5",
            "results": results,
        }

    @app.get("/api/sessions")
    async def search_sessions(
        q: str = Query("", max_length=200),
        status: str | None = Query(None, max_length=32),
        template_id: str | None = Query(None, max_length=64),
        limit: int = Query(25, ge=1, le=100),
        offset: int = Query(0, ge=0, le=100000),
    ):
        return history_page(q, status, template_id, limit, offset)

    @app.get("/api/sessions/{session_id}")
    async def get_session(session_id: str):
        data = runtime.store.db_get_session(session_id)
        if not data:
            return JSONResponse({"error": "not found"}, status_code=404)
        summary = runtime.store.db_vote_summary(session_id)
        data["votes"] = summary["votes"]
        data["vote_tally"] = summary["plurality"]
        data["vote_summary"] = summary
        data["ballot_version"] = summary["ballot_version"]
        data["eligible_candidate_ids"] = (
            summary["eligible_candidate_ids"]
            if summary["ballot_version"] == 1
            else None
        )
        return JSONResponse(data)

    @app.get("/api/sessions/{session_id}/export.md")
    async def export_session(session_id: str):
        data = runtime.store.db_get_session(session_id)
        if not data:
            return JSONResponse({"error": "not found"}, status_code=404)
        md = [f"# Agora Session: {_md_text(data['question'])}\n"]
        md.append(f"**State:** {data['status']}  ")
        md.append(f"**Intent:** {_md_text(data['intent'] or '—')}  ")
        md.append(f"**Route:** {', '.join(data['route'])}  ")
        md.append(f"**Created:** {data['created_at']}  ")
        md.append(f"**Tokens: {runtime._format_tokens(data['total_tokens'])}**  ")
        md.append(f"**Time: {runtime._format_duration(data['elapsed_total'])}**  ")
        md.append(
            "Usage is the recorded subtotal; missing/failed calls may have unknown billable usage.  "
        )
        md.append(f"**Metric:** {data['metric_status']}  ")
        if data["error_code"]:
            md.append(f"**Outcome code:** {data['error_code']}  ")
        md.append(
            "Model output below is untrusted Markdown; use a sanitized renderer.  "
        )
        md.append(
            "Each model answer is a block quote. Headings, citation checks and ballot data "
            "outside a quote were written by Agora.\n"
        )
        try:
            worksheet = runtime.store.db_get_worksheet(session_id)
        except WorksheetError as exc:
            if exc.status_code == 404:
                raise HTTPException(404, "session not found") from None
            md.append("Reader worksheet unavailable.\n")
        else:
            if worksheet["version"]:
                md.append(worksheet_markdown(worksheet))
        md.append("## Provenance\n")
        provenance = data["provenance"]
        md.append("Status: " + provenance["status"] + "\n")
        if not data["participation"]["attempt_capture_known"]:
            md.append("The ledger records observed attempts. The total number of inference submissions is unknown.\n")
        if provenance["status"] in {"captured", "digest_mismatch"}:
            md.append("SHA256: " + provenance["sha256"] + "\n")
            record = {
                "run": provenance,
                "calls": data["usage"]["ledger"],
                "preflight_refusals": data["participation"]["refusals"],
            }
            md.append(
                "    "
                + json.dumps(record, ensure_ascii=True, indent=2).replace(
                    "\n", "\n    "
                )
                + "\n"
            )
        md.append("---\n")
        md.append(
            "## Attached sources\n\nSource state: " + data["source_status"] + "\n"
        )
        md.append("Untrusted source material; not independently verified.\n")
        for source in data["sources"]:
            md.append("### " + _md_text(source["name"]) + "\n")
            md.append(source["id"] + " · SHA256: " + source["sha256"] + "\n")
            md.append(markdown_literal(source["text"]) + "\n")
        rounds = {}
        for r in data["responses"]:
            rounds.setdefault(r["round"], []).append(r)
        for round_num in sorted(rounds.keys()):
            md.append(f"\n## Round {round_num}\n")
            for r in rounds[round_num]:
                md.append(
                    f"\n### {_md_text(r['member_name'])} ({_md_text(r['member_id'])})\n"
                )
                md.append(
                    f"_State: {r['status']} · {r['answer_kind']} · Time: {runtime._format_duration(r['elapsed'])} · Tokens: {runtime._format_tokens(r['tokens'])}"
                    + (
                        " (estimated)"
                        if r["tokens_estimated"]
                        else " (provider-reported)"
                    )
                    + "_\n"
                )
                if r["error_code"]:
                    md.append(f"Outcome code: {r['error_code']}\n")
                md.append(markdown_quote(r["text"]))
                md.extend(markdown_report(r["citations"], session_id))
                md.append("\n")
        if (
            data.get("agreement_before") is not None
            and data.get("agreement_after") is not None
        ):
            delta = (data["agreement_after"] or 0) - (data["agreement_before"] or 0)
            md.append("\n## Convergence\n")
            md.append(f"- Agreement after round 1: **{data['agreement_before']}/100**")
            md.append(f"- Agreement after round 2: **{data['agreement_after']}/100**")
            md.append(f"- Movement: **{('+' if delta > 0 else '')}{delta}**")
            if data.get("fault_line"):
                md.append(f"- Main fault line: {_md_text(data['fault_line'])}")
            md.append("")
        summary = runtime.store.db_vote_summary(session_id)
        md.append("\n## Peer Endorsements\n")
        md.append(f"**Ballot status:** {summary['ballot_status']}  ")
        md.append(
            f"**Eligible answers:** {', '.join(summary['eligible_candidate_ids']) or 'none'}  "
        )
        md.append("Peer consensus excludes your separate, replaceable human vote.\n")
        if summary["unavailable_voter_ids"]:
            md.append(
                "No counted peer ballot: "
                + ", ".join(summary["unavailable_voter_ids"])
                + "\n"
            )
        for voter, ranked in summary["matrix"].items():
            md.append(f"- **{voter}**: {' → '.join(ranked)}")
        md.append("\n### First-choice tally\n")
        for cid, count in summary["plurality"].items():
            md.append(f"- **{cid}**: {count}")
        md.append("\n### Rank-aggregate points\n")
        for cid, points in summary["borda"].items():
            md.append(f"- **{cid}**: {points}")
        md.append(f"\n**Consensus:** {summary['consensus']}")
        if summary["leader"]:
            md.append(f"**Most endorsed:** {summary['leader']}")
        if summary["human_vote"]:
            vote = summary["human_vote"]
            md.append(
                f"\n### Your vote\n\n- **{vote['voted_for_id']}**: {_md_text(vote['reason'])}"
            )
        if summary["legacy_votes"]:
            md.append("""
Historical ballot rows are preserved as unverified diagnostics; they are not rescored or counted.
""")
        md.append("\n### Canonical ballot data\n")
        md.append(
            "```json\n"
            + json.dumps(summary, ensure_ascii=True, sort_keys=True, indent=2)
            + "\n```"
        )
        return StreamingResponse(
            iter(["\n".join(md)]),
            media_type="text/markdown",
            headers={
                "Content-Disposition": f'attachment; filename="agora-{session_id[:8]}.md"'
            },
        )

    @app.get("/api/stats")
    async def stats_json():
        return runtime.store.db_stats()

    @app.get("/api/quota")
    async def api_quota():
        """Today's recorded subtotal plus estimated/unknown/legacy call counts.

        This is not a provider billing balance: missing usage may be billable.
        """
        return runtime.store.db_quota_today()

    @app.get("/api/templates")
    async def list_templates():
        """List available council templates (Phase 6 marketplace)."""
        return {
            "profile": runtime.profile_view(),
            "roster": runtime.roster_view(),
            "templates": [
                {
                    "id": t["id"],
                    "name": t["name"],
                    "emoji": t["emoji"],
                    "description": t["description"],
                    "members": [
                        {
                            "id": m["id"],
                            "name": m.get("name"),
                            "emoji": m.get("emoji"),
                            "role": m.get("role"),
                        }
                        for m in t["members"]
                    ],
                }
                for t in TEMPLATES
            ]
        }

    @app.post("/api/council/from-template")
    async def council_from_template(request: Request):
        """Run a deliberation using a pre-built template (Phase 6 marketplace)."""
        body = await parse_request(request, CouncilRequest)
        template_id = body.template_key
        question = body.question
        (force_all, skip_round2, skip_vote) = (
            body.force_all,
            body.skip_round2,
            body.skip_vote,
        )
        (image_data_url, max_session_tokens) = (
            body.image_data_url,
            body.max_session_tokens,
        )
        if not template_id:
            return JSONResponse({"error": "template is required"}, status_code=400)
        if not question:
            return JSONResponse({"error": "question is required"}, status_code=400)
        overrides_list = resolve_members(template_id)
        if overrides_list is None:
            return JSONResponse(
                {
                    "error": f"unknown template '{template_id}'",
                    "available": [t["id"] for t in TEMPLATES],
                },
                status_code=400,
            )
        member_overrides = {ov["id"]: ov for ov in overrides_list if "id" in ov}
        if force_all:
            route = None
        else:
            route = list(member_overrides.keys())
        if request.headers.get("last-event-id"):
            raise HTTPException(
                400, "Last-Event-ID replay is unsupported; inspect the stored session"
            )
        return runtime.foreground_response(
            question,
            force_all,
            skip_round2,
            skip_vote,
            image_data_url=image_data_url,
            sources=body.sources,
            max_session_tokens=max_session_tokens,
            member_overrides=member_overrides,
            template_id=template_id,
        )

    @app.post("/api/council/async")
    async def council_async(request: Request):
        """Queue a background deliberation. Returns immediately with session_id (Phase 6)."""
        body = await parse_request(request, CouncilRequest)
        template_id = body.template_key or None
        question = body.question
        (force_all, skip_round2, skip_vote) = (
            body.force_all,
            body.skip_round2,
            body.skip_vote,
        )
        (image_data_url, max_session_tokens) = (
            body.image_data_url,
            body.max_session_tokens,
        )
        if not question:
            return JSONResponse({"error": "question is required"}, status_code=400)
        session_id = str(uuid.uuid4())[:12]
        member_overrides = None
        if template_id:
            overrides_list = resolve_members(template_id)
            if overrides_list is None:
                return JSONResponse(
                    {"error": f"unknown template '{template_id}'"}, status_code=400
                )
            member_overrides = {ov["id"]: ov for ov in overrides_list if "id" in ov}
        ticket = runtime._reserve_session(session_id)
        queue_position = ticket.queue_position
        try:
            runtime.begin_session(
                session_id,
                question,
                status="queued",
                template_id=template_id,
                mode="background",
                member_overrides=member_overrides,
                image_data_url=image_data_url,
                sources=body.sources,
                options={
                    "force_all": force_all,
                    "skip_round2": skip_round2,
                    "skip_vote": skip_vote,
                    "max_session_tokens": max_session_tokens,
                    "image_present": image_data_url is not None,
                },
            )
            job = asyncio.create_task(
                runtime._run_async_council(
                    session_id,
                    question,
                    force_all=force_all,
                    skip_round2=skip_round2,
                    skip_vote=skip_vote,
                    image_data_url=image_data_url,
                    sources=body.sources,
                    max_session_tokens=max_session_tokens,
                    member_overrides=member_overrides,
                    template_id=template_id,
                    _admission=ticket,
                )
            )
            runtime.ASYNC_TASKS[session_id] = {"task": job, "admission": ticket}
            job.add_done_callback(
                lambda task: runtime._background_finished(session_id, task)
            )
        except BaseException:
            ticket.release()
            raise
        return {
            "session_id": session_id,
            "status": "queued",
            "queue_position": queue_position,
            "poll_url": f"/api/council/async/{session_id}",
            "export_url": f"/api/sessions/{session_id}/export.md",
        }

    @app.get("/api/council/async/{session_id}")
    async def get_async_status(session_id: str):
        """SQLite is authoritative even after task handles vanish or a restart."""
        session = runtime.store.db_get_session(session_id)
        if not session:
            return JSONResponse(
                {"error": "unknown session_id", "session_id": session_id},
                status_code=404,
            )
        return {
            "queue_position": runtime.ASYNC_TASKS[session_id][
                "admission"
            ].queue_position
            if session_id in runtime.ASYNC_TASKS
            and runtime.ASYNC_TASKS[session_id].get("admission")
            else 0,
            "session_id": session_id,
            "status": session["status"],
            "question": session["question"],
            "started_at": session["started_at"],
            "finished_at": session["finished_at"],
            "total_tokens": session["total_tokens"],
            "elapsed": session["elapsed_total"],
            "error_code": session["error_code"],
            "notification_status": session["notification_status"],
            "metric_status": session["metric_status"],
            "template_id": session["template_id"],
            "usage": {k: v for (k, v) in session["usage"].items() if k != "ledger"},
        }

    @app.post("/api/upload")
    async def upload_image(request: Request):
        """Accept an image upload, return a data URL the UI can pass back to /api/council."""
        body = await parse_request(request, UploadRequest)
        try:
            (data_url, size_bytes) = body.validated_image()
        except ValueError:
            return JSONResponse({"error": "invalid or corrupt image"}, status_code=422)
        return {
            "data_url": data_url,
            "filename": body.filename,
            "size_bytes": size_bytes,
        }

    @app.post("/api/council")
    async def council(request: Request):
        body = await parse_request(request, CouncilRequest)
        last_event_id = request.headers.get("last-event-id", "")
        template_id = body.template_key or None
        member_overrides = None
        if template_id:
            member_overrides = {
                member["id"]: member for member in resolve_members(template_id)
            }
        question = body.question
        (force_all, skip_round2, skip_vote) = (
            body.force_all,
            body.skip_round2,
            body.skip_vote,
        )
        (image_data_url, max_session_tokens) = (
            body.image_data_url,
            body.max_session_tokens,
        )
        if not question:
            return JSONResponse({"error": "question is required"}, status_code=400)
        if last_event_id:
            raise HTTPException(
                400, "Last-Event-ID replay is unsupported; inspect the stored session"
            )
        return runtime.foreground_response(
            question,
            force_all,
            skip_round2,
            skip_vote,
            image_data_url=image_data_url,
            sources=body.sources,
            max_session_tokens=max_session_tokens,
            template_id=template_id,
            member_overrides=member_overrides,
        )

    @app.post("/api/sessions/{session_id}/vote")
    async def submit_vote(session_id: str, request: Request):
        """Human votes on which council member gave the best response."""
        body = await parse_request(request, VoteRequest)
        (voted_for, reason) = (body.voted_for_id, body.reason)
        if not voted_for:
            return JSONResponse({"error": "voted_for_id required"}, status_code=400)
        runtime.store.db_save_ballot(
            session_id, "human", {"ranking": [voted_for], "reason": reason}
        )
        return {"ok": True, "voted_for": voted_for}

    @app.get("/api/sessions/{session_id}/votes")
    async def get_votes(session_id: str):
        """Return the same persisted candidate/ballot aggregate as the live stream."""
        summary = runtime.store.db_vote_summary(session_id)
        if summary is None:
            raise HTTPException(404, "session not found")
        return summary
