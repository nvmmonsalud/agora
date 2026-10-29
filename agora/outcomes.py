"""Canonical outcomes shared by member persistence, SSE and background runs.

This is not a usage ledger or scheduler. Token uncertainty remains the legacy
contract until M1.4; reasoning fragments are diagnostics, never final answers.
"""
from dataclasses import dataclass, field
from typing import Literal


MemberStatus = Literal["running", "completed", "partial", "failed", "no_answer", "cancelled", "skipped"]
RunStatus = Literal["queued", "running", "completed", "partial", "failed", "cancelled", "interrupted", "legacy_unverified"]
# The only status that means a run finished on purpose. Everything else in
# TERMINAL_STATUSES stopped for a reason and is not evidence of a completed study.
COMPLETED_STATUS = "completed"
TERMINAL_STATUSES = frozenset({COMPLETED_STATUS, "partial", "failed", "cancelled", "interrupted", "legacy_unverified"})


@dataclass(frozen=True)
class MemberOutcome:
    member_id: str
    member_name: str
    status: MemberStatus
    text: str = ""
    elapsed: float | None = None
    tokens: int | None = None
    tokens_estimated: bool = True
    reasoning_tokens: int = 0
    finish_reason: str | None = None
    error_code: str | None = None

    @property
    def answer_kind(self) -> str:
        """Content availability only; status/finish_reason say whether it completed."""
        return "visible" if self.text.strip() else "no_visible_answer"

    def event(self) -> dict:
        return {
            "type": "done" if self.status == "completed" else "member_end",
            "member": self.member_id, "status": self.status,
            "text": self.text, "answer_kind": self.answer_kind,
            "elapsed": self.elapsed, "tokens": self.tokens,
            "tokens_estimated": self.tokens_estimated,
            "reasoning_tokens": self.reasoning_tokens,
            "finish_reason": self.finish_reason, "error_code": self.error_code,
            "_outcome": self,
        }


@dataclass
class RunOutcome:
    session_id: str
    intent: str = ""
    route: list[str] = field(default_factory=list)
    total_tokens: int = 0
    metric_status: str = "not_requested"
    issues: set[str] = field(default_factory=set)
    members: list[MemberOutcome] = field(default_factory=list)
    # aclose explicitly closes the currently suspended member wrapper. Merely
    # breaking an async-for loop does NOT close its asynchronous generator.
    active_member: object | None = None
    citation_requested: bool = False

    def terminal_status(self) -> RunStatus:
        useful = any(member.text.strip() for member in self.members)
        if not useful:
            return "failed"
        if self.issues or any(member.status != "completed" for member in self.members):
            return "partial"
        return "completed"

    @property
    def error_code(self) -> str | None:
        """Stable lexicographic summary of issues, not a causal priority claim."""
        if self.issues:
            return sorted(self.issues)[0]
        if any(member.status != "completed" for member in self.members):
            return "member_outcome_unavailable"
        return None
