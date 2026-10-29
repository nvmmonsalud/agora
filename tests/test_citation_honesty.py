"""A citation the policy cannot parse must not be reported as no citation at all.

Observed on a live run (session a430a074-897): the model cited the correct source and the
correct line range, but wrapped the marker in fullwidth brackets —

    【src_25425fbba544498a:L3-L3】

The V1 policy matches ASCII `[src_…]` only, so the marker was not even a candidate and the
report said `no_citations`. The answer had cited; the report claimed it had not. That is the
one thing a mechanical report must never do, whatever the policy can or cannot parse.
"""

from agora.citations import CITATION_POLICY, citation_report

SOURCE_ID = "src_25425fbba544498a"
SOURCES = [
    {
        "id": SOURCE_ID,
        "name": "filing-note.txt",
        "sha256": "b" * 64,
        "text": "FILING NOTE\nMatter: Kestrel-7.\nThe notice was submitted on 2026-10-16, "
                "fifteen days after the window opened on 2026-10-01.\n",
    }
]


def _report(text, policy=CITATION_POLICY):
    return citation_report(
        text,
        sources=SOURCES,
        source_status="captured",
        provenance={"status": "captured", "snapshot": {"citation_policy": policy}},
        response_status="completed",
    )


def test_fullwidth_marker_is_flagged_even_though_the_policy_cannot_parse_it():
    """The legacy status is a verdict about the policy; the flag is the fact about the answer.

    `test_evaluation_v3_integration.py` pins `no_citations` for a CJK marker under the legacy
    policy, and historical evidence must stay comparable, so the status is not reclassified.
    Detection is additive and never becomes acceptance: resolved_count stays 0.
    """
    report = _report(f"The note records 2026-10-16 【{SOURCE_ID}:L3-L3】, so it was late.")
    assert report["status"] == "no_citations"
    assert report["citation_like_text"] is True
    assert report["resolved_count"] == 0
    assert report["invalid_count"] == 0


def test_canonical_ascii_marker_still_resolves():
    report = _report(f"The note records 2026-10-16 [{SOURCE_ID}:L3-L3], so it was late.")
    assert report["status"] == "checked"
    assert report["resolved_count"] == 1


def test_text_without_any_marker_still_says_no_citations():
    report = _report("The notice was submitted on 2026-10-16.")
    assert report["status"] == "no_citations"
    assert report["citation_like_text"] is False
