
from scripts.chunk_ecfr_regulations import (
    group_paragraphs,
    paragraph_label,
    make_chunk
)


def test_paragraph_label_extracts_nested_labels():
    assert paragraph_label("(a)(1) Example text") == "(a)(1)"
    assert paragraph_label("(i) Example text") == "(i)"
    assert paragraph_label("Introductory text") is None


def test_grouping_keeps_paragraphs_intact():
    paragraphs = [
        {"text": "A" * 10, "label": "(a)"},
        {"text": "B" * 10, "label": "(b)"},
        {"text": "C" * 10, "label": "(c)"}
    ]

    groups = group_paragraphs(paragraphs, max_chars=25)

    assert groups == [
        [paragraphs[0]],
        [paragraphs[1]],
        [paragraphs[2]]
    ]


def test_oversized_paragraph_is_not_split():
    paragraph = {"text": "X" * 5000, "label": "(a)"}

    groups = group_paragraphs([paragraph], max_chars=100)

    assert len(groups) == 1
    assert groups[0][0]["text"] == "X" * 5000


def test_chunk_metadata_and_stable_id():
    section = {
        "section_number": "1005.1",
        "heading": "§ 1005.1 Authority and purpose.",
        "hierarchy": {"path": "/title-12/section-1005.1"},
        "amendment_history": ["[76 FR 81023]"]
    }

    group = [
        {"text": "(a) Authority. Example.", "label": "(a)"},
        {"text": "(b) Purpose. Example.", "label": "(b)"}
    ]

    first = make_chunk(
        "1005", "Regulation E", section, group, 0, "abc"
    )
    second = make_chunk(
        "1005", "Regulation E", section, group, 0, "abc"
    )

    assert first["chunk_id"] == second["chunk_id"]
    assert first["cfr_citation"] == "12 CFR 1005.1"
    assert first["paragraph_labels"] == ["(a)", "(b)"]
    assert first["snapshot_date"] == "2026-11-24"
    assert first["effective_date"] is None
    assert first["amendment_history"] == ["[76 FR 81023]"]
    assert "(a) Authority. Example." in first["content"]
