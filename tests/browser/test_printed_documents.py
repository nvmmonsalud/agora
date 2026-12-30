"""Documents printed to PDF by Chromium must import: the cost of a stricter importer is counted
in ordinary files, and these are the ordinary files this suite can make for itself."""

import pytest

from agora.pdf import MAX_PDF_BYTES, extract_pdf_text

_TERMS = ("The supplier shall deliver the goods within thirty days of the order date. "
          "Late delivery incurs a penalty of 0.5% per day.")
DOCUMENTS = [
    ("one line", "<p>Net position: -5,000 USD, non-binding.</p>",
     [["Net position: -5,000 USD, non-binding."]]),
    ("a link", f"<p>See <a href='https://example.test/terms'>the full terms</a> for details. {_TERMS}</p>",
     [["See the full terms for details.", "Late delivery incurs a penalty of 0.5% per day."]]),
    ("a table", "<table border=1><tr><th>Item</th><th>Qty</th><th>Price</th></tr>"
                "<tr><td>Widget 1</td><td>3</td><td>$19.99</td></tr>"
                "<tr><td>Widget 2</td><td>6</td><td>$38.99</td></tr></table>",
     [["Item Qty Price", "Widget 1 3 $19.99", "Widget 2 6 $38.99"]]),
    ("two pages", "<p>Page one: summary of terms.</p><div style='page-break-before:always'></div>"
                  "<p>Page two: Clause 7, the auditor withdrew its opinion.</p>",
     [["Page one: summary of terms."], ["Page two: Clause 7, the auditor withdrew its opinion."]]),
]


@pytest.mark.parametrize("body, pages", [document[1:] for document in DOCUMENTS],
                         ids=[document[0] for document in DOCUMENTS])
def test_a_document_printed_by_chromium_is_imported_whole(browser_page, body, pages):
    page = browser_page.page
    page.set_content(f"<html><body style='font-family: serif'>{body}</body></html>")
    document = page.pdf()
    assert len(document) <= MAX_PDF_BYTES, "this fixture must stay under the import limit"

    result = extract_pdf_text(document)

    assert result["page_count"] == len(pages)
    lines = result["text"].split("\n")
    ends = [*result["page_lines"][1:], len(lines)]
    for start, end, shown in zip(result["page_lines"], ends, pages):
        text = " ".join(" ".join(lines[start + 1:end]).split())
        for sentence in shown:
            assert sentence in text
    assert not browser_page.external and not browser_page.errors
