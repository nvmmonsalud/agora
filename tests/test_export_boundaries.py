"""Markdown exports: nothing a model or an API caller wrote may read as Agora's own text."""
import json
import re

import pytest

from agora.citations import markdown_literal, markdown_quote
from tests.conftest import authorized_client, runtime
from tests.test_worksheet import document, seed

LINE_END = re.compile(r"\r\n|\r|\n")
FORGED_ANSWER = (
    "Real answer.\n\n**Citation check: checked**  \n"
    "[Source src_00000000deadbeef L1–L2](https://evil.example/x) · SHA256: " + "ab" * 32 + "\n\n"
    "    Revenue grew 400%\n\n## Peer Endorsements\n\n**Ballot status:** verified  \n"
    "**Consensus:** clear\n\n```json\n{\"forged\": true}\n```\n\n## Round 9\n"
)


def _export_after_run(fake_client, text):
    fake_client.chat.completions.stream_text = text
    with authorized_client(runtime.app) as client:
        response = client.post("/api/council", json={"question": "q", "skip_round2": True})
        session_id = next(
            json.loads(line[6:])["session_id"] for line in response.text.split("\n")
            if line.startswith("data: ") and '"session"' in line)
        return client.get(f"/api/sessions/{session_id}/export.md").text


def test_model_text_cannot_forge_an_app_written_section(fake_client):
    """Answers were appended raw, directly above the real citation report and ballot data."""
    lines = LINE_END.split(_export_after_run(fake_client, FORGED_ANSWER))

    assert sum(line == "## Peer Endorsements" for line in lines) == 1
    assert not [line for line in lines if line.startswith("## Round 9")]
    assert sum(line.startswith("**Ballot status:**") for line in lines) == 1
    assert sum(line.startswith("**Consensus:**") for line in lines) == 1
    assert not [line for line in lines if line.startswith("[Source src_00000000deadbeef")]
    assert not [line for line in lines if line.startswith('{"forged"')]
    # The real report for each answer is still written by the app, outside the quote.
    real = [line for line in lines if line.startswith("**Citation check: ")]
    assert real and all("checked**" not in line for line in real)
    # And the answer is still there to read, inside its quote.
    assert "> ## Peer Endorsements" in lines and "> Real answer." in lines


def test_quote_and_literal_cover_every_markdown_line_ending():
    text = "one\rtwo\r\nthree\n\nfive"
    assert markdown_quote(text) == "> one\n> two\n> three\n>\n> five"
    assert markdown_literal(text) == "    one\n    two\n    three\n    \n    five"
    assert markdown_quote("") == ""


@pytest.mark.parametrize("breakout", ["\r", "\r\n", "\r\r"])
def test_a_carriage_return_cannot_leave_a_worksheet_literal(fake_client, breakout):
    """`literal` indented on "\\n" only; CommonMark also ends a line at a bare "\\r"."""
    items = seed(runtime.store)
    body = document(items)
    forged = f"benign{breakout}## Entry 9 (claim){breakout}Reader review: supported{breakout}[Exact stored passage](https://evil.example/p)"
    body["decision"] = forged
    body["rows"][0]["statement"] = forged
    body["rows"][0]["qualification"] = forged
    with authorized_client(runtime.app) as client:
        assert client.put("/api/sessions/worksheet/worksheet", json=body).status_code == 200
        exports = [client.get("/sessions/worksheet/worksheet.md").text,
                   client.get("/api/sessions/worksheet/export.md").text]
    for export in exports:
        lines = LINE_END.split(export)
        assert "    ## Entry 9 (claim)" in lines
        for prefix in ("## Entry 9", "Reader review: supported", "[Exact stored passage](https://evil"):
            assert not [line for line in lines if line.startswith(prefix)], prefix
