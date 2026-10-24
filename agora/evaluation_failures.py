"""Sanitized failures for submitted evaluation answers.

These carry only a finite reason code and validated token counts. Provider text
and answer fragments must stay in the private response journal.
"""

from __future__ import annotations

from enum import StrEnum


class EvaluationAnswerFailureReason(StrEnum):
    INVALID_ANSWER = "invalid_answer"
    EMPTY_FINAL_ANSWER = "empty_final_answer"
    EMPTY_FINAL_AT_OUTPUT_LIMIT = "empty_final_at_output_limit"
    LENGTH_TRUNCATED_ANSWER = "length_truncated_answer"
    UNEXPECTED_FINISH_REASON = "unexpected_finish_reason"
    RESPONSE_TOO_LARGE = "response_too_large"
    REPORTED_OUTPUT_OVERRUN = "reported_output_overrun"


_REASONS = frozenset(reason.value for reason in EvaluationAnswerFailureReason)


def _count(value):
    return value if type(value) is int and value >= 0 else None


class EvaluationAnswerFailure(Exception):
    """A non-retryable submitted call with optional trustworthy usage."""

    def __init__(self, reason, *, prompt_tokens=None, completion_tokens=None,
                 total_tokens=None):
        safe_reason = reason.value if isinstance(reason, EvaluationAnswerFailureReason) else reason
        if type(safe_reason) is not str or safe_reason not in _REASONS:
            safe_reason = EvaluationAnswerFailureReason.INVALID_ANSWER.value

        prompt = _count(prompt_tokens)
        completion = _count(completion_tokens)
        total = _count(total_tokens)
        # Token counts are useful only as a coherent usage tuple. Unknown or
        # malformed fields stay unknown; never infer zero for a missing field.
        if prompt is None or completion is None or total is None or prompt + completion != total:
            prompt = completion = total = None

        self.reason = safe_reason
        self.prompt_tokens = prompt
        self.completion_tokens = completion
        self.total_tokens = total
        super().__init__(safe_reason)
