import json
from pathlib import Path

try:
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.utils import get_column_letter
except ImportError:
    raise SystemExit("openpyxl is missing. Run: python -m pip install openpyxl")

SOURCE = Path("artifacts/retrieval/m12/m12_candidate_relevance_review.json")
OUTPUT = Path("artifacts/retrieval/m12/m12_candidate_relevance_review.xlsx")

if not SOURCE.exists():
    raise FileNotFoundError(f"Missing input: {SOURCE}")

data = json.loads(SOURCE.read_text(encoding="utf-8"))
records = data["records"]

if not isinstance(records, list) or not records:
    raise ValueError("The candidate review JSON contains no records.")

required = {
    "query_id", "query", "cfr_citation", "regulation",
    "section_heading", "source_url", "snapshot_date",
    "effective_date", "chunk_count", "retriever_ranks",
    "was_existing_gold_label", "content",
    "manual_judgment", "review_notes"
}

for i, record in enumerate(records, start=1):
    missing = required - set(record)
    if missing:
        raise ValueError(f"Record {i} is missing fields: {sorted(missing)}")

wb = Workbook()
ws = wb.active
ws.title = "Candidate Review"

headers = [
    "Query ID",
    "Query",
    "CFR Citation",
    "Regulation",
    "Section Heading",
    "BM25 Rank",
    "Dense Rank",
    "Hybrid Rank",
    "Existing Gold Label",
    "Snapshot Date",
    "Effective Date",
    "Chunk Count",
    "Manual Judgment",
    "Review Notes",
    "Source URL",
    "Full Regulatory Content",
    "Content Truncated"
]

ws.append(headers)

for record in records:
    content = record.get("content") or ""
    truncated = len(content) > 32000
    if truncated:
        content = content[:32000] + "\n[TRUNCATED: see source JSON for complete content]"

    ranks = record.get("retriever_ranks") or {}

    ws.append([
        record.get("query_id"),
        record.get("query"),
        record.get("cfr_citation"),
        record.get("regulation"),
        record.get("section_heading"),
        ranks.get("bm25"),
        ranks.get("dense"),
        ranks.get("hybrid"),
        record.get("was_existing_gold_label"),
        record.get("snapshot_date"),
        record.get("effective_date"),
        record.get("chunk_count"),
        record.get("manual_judgment") or "",
        record.get("review_notes") or "",
        record.get("source_url"),
        content,
        "YES" if truncated else "NO"
    ])

# Header formatting
for cell in ws[1]:
    cell.font = Font(bold=True, color="FFFFFF")
    cell.fill = PatternFill("solid", fgColor="244062")
    cell.alignment = Alignment(wrap_text=True, vertical="center")

ws.row_dimensions[1].height = 32

# Readability and navigation
widths = {
    1: 12, 2: 58, 3: 19, 4: 18, 5: 58,
    6: 12, 7: 12, 8: 12, 9: 18, 10: 15,
    11: 15, 12: 13, 13: 22, 14: 48, 15: 65,
    16: 90, 17: 18
}

for column, width in widths.items():
    ws.column_dimensions[get_column_letter(column)].width = width

ws.freeze_panes = "A2"
ws.auto_filter.ref = ws.dimensions
ws.sheet_view.showGridLines = False

# Wrap long text while keeping the sheet usable.
for row in ws.iter_rows(min_row=2):
    for cell in row:
        cell.alignment = Alignment(vertical="top", wrap_text=True)

# Manual judgment dropdown; deliberately no pre-filled judgments.
judgment = DataValidation(
    type="list",
    formula1='"RELEVANT,PARTIALLY_RELEVANT,NOT_RELEVANT,UNCERTAIN"',
    allow_blank=True
)
judgment.error = "Choose one of the listed judgment values."
judgment.errorTitle = "Invalid judgment"
judgment.prompt = "Review the query and regulation section before assigning a label."
judgment.promptTitle = "Manual relevance judgment"
ws.add_data_validation(judgment)
judgment.add(f"M2:M{ws.max_row}")

# Highlight fields intended for human review.
for row in range(2, ws.max_row + 1):
    ws.cell(row, 13).fill = PatternFill("solid", fgColor="FFF2CC")
    ws.cell(row, 14).fill = PatternFill("solid", fgColor="FFF2CC")

# Instructions sheet
instructions = wb.create_sheet("Instructions")
instruction_rows = [
    ["M12 CANDIDATE RELEVANCE REVIEW"],
    ["Purpose", "Human assessment of whether each retrieved CFR section is relevant to its associated query."],
    ["Important", "Do not assume a section is relevant merely because a retriever returned it."],
    ["RELEVANT", "The section directly answers or materially supports the query."],
    ["PARTIALLY_RELEVANT", "The section is related but covers only part of the query or applies under a narrower condition."],
    ["NOT_RELEVANT", "The section does not materially answer the query."],
    ["UNCERTAIN", "The section cannot be confidently classified; add an explanation in Review Notes."],
    ["Manual Judgment", "Select a value from the dropdown in the Candidate Review sheet."],
    ["Review Notes", "Explain scope, applicability, exclusions, ambiguity, or why a section is relevant."],
    ["Existing Gold Label", "Indicates whether the candidate was already included in the original gold labels. It is not a substitute for review."],
    ["Ranks", "Lower rank means a higher position in that retriever's results. Blank means the section was not in that method's displayed ranking."],
    ["Regulatory Content", "The section text is included for review. If Content Truncated is YES, consult the complete source JSON."],
    ["Source Snapshot", data.get("snapshot_date", "")],
    ["Candidate Records", len(records)],
    ["Queries", data.get("source_query_count", "")],
    ["Output", str(OUTPUT)]
]

for row in instruction_rows:
    instructions.append(row)

instructions.column_dimensions["A"].width = 28
instructions.column_dimensions["B"].width = 115
instructions.freeze_panes = "A2"
instructions.sheet_view.showGridLines = False

for cell in instructions[1]:
    cell.font = Font(bold=True, color="FFFFFF", size=14)
    cell.fill = PatternFill("solid", fgColor="244062")

for row in instructions.iter_rows(min_row=2):
    row[0].font = Font(bold=True)
    row[0].alignment = Alignment(vertical="top", wrap_text=True)
    row[1].alignment = Alignment(vertical="top", wrap_text=True)

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
wb.save(OUTPUT)

# Reopen and verify the saved workbook.
check = load_workbook(OUTPUT, read_only=False)
review_sheet = check["Candidate Review"]

assert review_sheet.max_row == len(records) + 1
assert review_sheet.max_column == len(headers)
assert review_sheet["M2"].value in ("", None)
assert review_sheet["N2"].value in ("", None)

print("M12 EXCEL REVIEW WORKBOOK CREATED")
print("Candidate records:", len(records))
print("Review rows:", review_sheet.max_row - 1)
print("Judgment cells initially blank:", all(
    review_sheet.cell(row, 13).value in ("", None)
    for row in range(2, review_sheet.max_row + 1)
))
print("Review notes initially blank:", all(
    review_sheet.cell(row, 14).value in ("", None)
    for row in range(2, review_sheet.max_row + 1)
))
print("Workbook:", OUTPUT)
print("Workbook size:", OUTPUT.stat().st_size, "bytes")
