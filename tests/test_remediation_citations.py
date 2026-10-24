"""V2 citation parser regressions; passage resolution stays mechanical."""

import copy
import hashlib

import pytest

from agora.citations import CITATION_POLICY, CITATION_POLICY_V2, citation_report
from agora.remediation_policies import citation_policy_v2, source_policy_v2
from agora.sources import prepare_sources


def sources(text="alpha\nbeta\ngamma"):
    return prepare_sources([{"name": "Synthetic note", "text": text}])


def report(text, policy=CITATION_POLICY_V2, *, items=None, source_status="captured"):
    return citation_report(
        text,
        sources=sources() if items is None else items,
        source_status=source_status,
        provenance={"status": "captured", "snapshot": {"citation_policy": copy.deepcopy(policy)}},
        response_status="completed",
    )


def test_v2_recognizes_ascii_and_balanced_wrapper_without_rewriting_raw_values():
    sid = sources()[0]["id"]
    ascii_marker = f"[{sid}:L1-L2]"
    wrapped_marker = f"【{sid}:L2-L3】"
    text = f"Claim {ascii_marker}; another {wrapped_marker}."
    result = report(text)
    assert result["version"] == 2
    assert result["noncanonical_marker_count"] == 1
    assert result["answer_sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert [item["marker"] for item in result["items"]] == [ascii_marker, wrapped_marker]
    assert result["items"][0]["quote"] == "alpha\nbeta"
    assert result["items"][0]["marker_syntax"] == "canonical"
    assert result["items"][1]["quote"] == "beta\ngamma"
    assert result["items"][1]["marker_syntax"] == "cjk-brackets"


@pytest.mark.parametrize("marker", [
    "【[src_0123456789abcdef:L1-L1]】",  # mixed openers are malformed
    "【src_0123456789abcdef:L1-L1]",   # wrong closer
    "[src_0123456789abcdef:L1-L1】",   # unbalanced wrapper
    "【src_0123456789abcdef:L1-L1",    # missing wrapper close
    "【src_0123456789ABCDEF:L1-L1】",  # uppercase digest is noncanonical
])
def test_malformed_or_mixed_wrappers_never_resolve(marker):
    result = report(marker)
    assert result["status"] == "issues"
    assert result["resolved_count"] == 0 and result["invalid_count"] == 1
    assert result["items"][0]["status"] == "malformed"
    assert result["items"][0]["marker_syntax"] == "malformed"


@pytest.mark.parametrize("marker,status", [
    ("【src_0123456789abcdef:L0-L1】", "out_of_range"),
    ("【src_0123456789abcdef:L2-L1】", "reversed_range"),
    ("【src_0123456789abcdef:L1-L4】", "out_of_range"),
    ("【src_0123456789abcdef:L1-L21】", "span_too_large"),
])
def test_wrapped_markers_use_existing_strict_span_bounds(marker, status):
    line_count = 21 if marker.endswith("L1-L21】") else 3
    text = "line\n".join(str(i) for i in range(1, line_count + 1))
    item = sources(text)
    # Build a marker that uses the actual id except in tests intentionally exercising range bounds.
    if marker.startswith("【src_0123456789abcdef:"):
        marker = marker.replace("src_0123456789abcdef", item[0]["id"])
    result = report(marker, items=item)
    assert result["items"][0]["status"] == status
    assert result["items"][0]["marker_syntax"] == "cjk-brackets"


def test_wrapped_marker_rejects_utf8_span_overflow_without_truncation():
    item = sources("界" * 1500)
    marker = f"【{item[0]['id']}:L1-L1】"
    result = report(marker, items=item)
    assert result["items"][0]["status"] == "span_too_large"
    assert result["items"][0]["marker"] == marker


def test_wrapped_unknown_source_is_not_a_resolved_citation():
    marker = "【src_0123456789abcdef:L1-L1】"
    result = report(marker)
    assert result["resolved_count"] == 0 and result["invalid_count"] == 1
    assert result["items"][0]["status"] == "unknown_source"
    assert result["items"][0]["marker_syntax"] == "cjk-brackets"
    assert result["noncanonical_marker_count"] == 1


def test_v2_marker_limit_applies_to_wrapped_candidates():
    sid = sources()[0]["id"]
    result = report((f"【{sid}:L1-L1】 " * 65).strip())
    assert result["status"] == "issues"
    assert result["limit_exceeded"] and len(result["items"]) == 64


def test_tampered_and_unknown_v2_policies_fail_closed():
    sid = sources()[0]["id"]
    text = f"Claim 【{sid}:L1-L1】"
    tampered = copy.deepcopy(CITATION_POLICY_V2)
    tampered["max_span_lines"] = 21
    unknown = {**CITATION_POLICY_V2, "future_key": True}
    assert report(text, policy=tampered)["status"] == "policy_unavailable"
    assert report(text, policy=unknown)["status"] == "policy_unavailable"


@pytest.mark.parametrize("key,value", [("version", 2.0), ("max_citations", 64.0), ("version", True)])
def test_v2_policy_json_type_aliases_fail_closed(key, value):
    policy = citation_policy_v2()
    policy[key] = value
    sid = sources()[0]["id"]
    assert report(f"【{sid}:L1-L1】", policy=policy)["status"] == "policy_unavailable"


def test_v1_report_shape_and_ascii_behavior_remain_unchanged():
    source = sources()[0]
    marker = f"[{source['id']}:L1-L2]"
    text = "Legacy claim " + marker
    result = report(text, policy=CITATION_POLICY)
    assert result == {
        "version": 1,
        "mechanical_only": True,
        "status": "checked",
        "answer_status": "completed",
        "answer_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "resolved_count": 1,
        "invalid_count": 0,
        "limit_exceeded": False,
        "items": [{
            "status": "resolved", "source_id": source["id"],
            "source_name": source["name"], "source_sha256": source["sha256"],
            "start_line": 1, "end_line": 2, "quote": "alpha\nbeta",
            "marker": marker, "marker_truncated": False,
        }],
    }
    assert report(text, policy=CITATION_POLICY)["items"] == result["items"]


def test_v2_policy_selectors_return_independent_copies():
    source_a = source_policy_v2()
    source_a["max_sources"] = 99
    citation_a = citation_policy_v2()
    citation_a["wrapped_syntax"] = "tampered"
    assert source_policy_v2()["max_sources"] == 4
    assert citation_policy_v2()["wrapped_syntax"] == "【src_<16 lowercase hex>:L<first>-L<last>】"
    assert CITATION_POLICY_V2["instruction"].find("only the canonical ASCII form") >= 0
    assert "wrapped form" not in CITATION_POLICY_V2["instruction"]
