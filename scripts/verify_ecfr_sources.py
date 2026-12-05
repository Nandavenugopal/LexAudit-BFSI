from pathlib import Path
from datetime import date
import json
import requests
from lxml import etree

PROJECT_ROOT = Path.cwd()
SNAPSHOT_DATE = "2026-11-24"
TITLE = 12

PARTS = {
    "1005": "Regulation E - Electronic Fund Transfers",
    "1022": "Regulation V - Fair Credit Reporting",
    "1026": "Regulation Z - Truth in Lending",
}

RAW_DIR = PROJECT_ROOT / "data" / "regulatory" / "raw"
ARTIFACT_DIR = PROJECT_ROOT / "artifacts" / "regulatory"
DOCS_DIR = PROJECT_ROOT / "docs" / "regulatory"

for directory in (RAW_DIR, ARTIFACT_DIR, DOCS_DIR):
    directory.mkdir(parents=True, exist_ok=True)

session = requests.Session()
session.headers.update({
    "User-Agent": "LexAudit-BFSI regulatory research project (academic use)"
})

results = []

print("=" * 65)
print("LEXAUDIT-BFSI — VERIFIED eCFR PART DOWNLOAD")
print("=" * 65)
print(f"Snapshot date: {SNAPSHOT_DATE}")
print(f"Title: {TITLE}")
print()

for part_number, part_description in PARTS.items():
    print("-" * 65)
    print(f"Downloading 12 CFR Part {part_number}")
    print(part_description)

    url = (
        f"https://www.ecfr.gov/api/versioner/v1/full/"
        f"{SNAPSHOT_DATE}/title-{TITLE}.xml"
    )

    response = session.get(
        url,
        params={"part": part_number},
        timeout=120
    )
    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "")
    if "xml" not in content_type.lower():
        raise RuntimeError(
            f"Part {part_number}: unexpected Content-Type: {content_type}"
        )

    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        recover=False,
        huge_tree=True
    )
    root = etree.fromstring(response.content, parser=parser)

    # IMPORTANT:
    # The eCFR part endpoint can return the requested DIV5 as the
    # document root. Do not search only for descendant DIV5 elements.
    root_name = etree.QName(root).localname
    root_number = root.get("N")
    root_type = root.get("TYPE")

    if root_name != "DIV5":
        raise RuntimeError(
            f"Part {part_number}: expected root DIV5, got {root_name}"
        )

    if root_number != part_number or root_type != "PART":
        raise RuntimeError(
            f"Part {part_number}: root validation failed. "
            f"Root attributes: {root.attrib}"
        )

    # Sections are DIV8 elements whose TYPE attribute is SECTION.
    sections = [
        element
        for element in root.iter()
        if etree.QName(element).localname == "DIV8"
        and element.get("TYPE") == "SECTION"
    ]

    if not sections:
        raise RuntimeError(
            f"Part {part_number}: no DIV8 SECTION elements found"
        )

    section_records = []
    for section in sections:
        section_number = section.get("N")
        heading_element = section.find("HEAD")

        heading = ""
        if heading_element is not None:
            heading = " ".join(
                " ".join(heading_element.itertext()).split()
            )

        section_records.append({
            "section_number": section_number,
            "heading": heading
        })

    section_numbers = [
        item["section_number"]
        for item in section_records
        if item["section_number"]
    ]

    raw_filename = (
        f"title_{TITLE}_part_{part_number}_{SNAPSHOT_DATE}.xml"
    )
    raw_path = RAW_DIR / raw_filename

    # Save the original response bytes, not a re-serialized XML tree.
    raw_path.write_bytes(response.content)

    result = {
        "title": TITLE,
        "part": part_number,
        "description": part_description,
        "snapshot_date": SNAPSHOT_DATE,
        "source_url": response.url,
        "http_status": response.status_code,
        "content_type": content_type,
        "response_bytes": len(response.content),
        "root_element": root_name,
        "root_attributes": dict(root.attrib),
        "section_count": len(sections),
        "first_section": section_numbers[0] if section_numbers else None,
        "last_section": section_numbers[-1] if section_numbers else None,
        "sections": section_records,
        "raw_xml_path": str(raw_path.relative_to(PROJECT_ROOT))
    }

    results.append(result)

    print(f"HTTP status:       {response.status_code}")
    print(f"Root:              {root_name}")
    print(f"Root part number:  {root_number}")
    print(f"Root type:         {root_type}")
    print(f"Response bytes:    {len(response.content):,}")
    print(f"Sections found:    {len(sections)}")
    print(f"First section:     {result['first_section']}")
    print(f"Last section:      {result['last_section']}")
    print(f"Saved raw XML:     {raw_path}")
    print("STATUS: VERIFIED")

# Save machine-readable verification results.
json_path = ARTIFACT_DIR / "m7_ecfr_source_verification.json"
json_path.write_text(
    json.dumps({
        "project": "LexAudit-BFSI",
        "snapshot_date": SNAPSHOT_DATE,
        "title": TITLE,
        "verification_completed": True,
        "verified_parts": len(results),
        "parts": results
    }, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

# Save a readable source-verification report.
report_lines = [
    "# M7 — eCFR Regulatory Source Verification",
    "",
    f"- Snapshot date: {SNAPSHOT_DATE}",
    f"- Source: Official eCFR Versioner API",
    f"- CFR title: {TITLE} — Banks and Banking",
    f"- Parts verified: {len(results)} of {len(PARTS)}",
    "",
    "## Verification results",
    ""
]

for item in results:
    report_lines.extend([
        f"### 12 CFR Part {item['part']} — {item['description']}",
        "",
        f"- HTTP status: {item['http_status']}",
        f"- Content type: {item['content_type']}",
        f"- XML root: {item['root_element']}",
        f"- Root TYPE: {item['root_attributes'].get('TYPE')}",
        f"- Root N: {item['root_attributes'].get('N')}",
        f"- Response size: {item['response_bytes']:,} bytes",
        f"- Sections found: {item['section_count']}",
        f"- First section: {item['first_section']}",
        f"- Last section: {item['last_section']}",
        f"- Raw XML: `{item['raw_xml_path']}`",
        f"- Source URL: {item['source_url']}",
        "",
    ])

report_lines.extend([
    "## Interpretation and limitations",
    "",
    "The official eCFR API returned each requested part as a DIV5 "
    "document root. Section elements were identified as DIV8 elements "
    "with TYPE=SECTION. The original response bytes were saved without "
    "re-serializing the XML.",
    "",
    "This milestone verifies source retrieval and XML structure only. "
    "It does not establish legal applicability to an individual "
    "complaint, determine a violation, or complete regulatory chunking, "
    "indexing, retrieval, or evidence verification.",
    ""
])

report_path = DOCS_DIR / "m7_ecfr_source_verification.md"
report_path.write_text("\n".join(report_lines), encoding="utf-8")

print()
print("=" * 65)
print("M7 SOURCE VERIFICATION SUMMARY")
print("=" * 65)
for item in results:
    print(
        f"Part {item['part']}: "
        f"{item['section_count']} sections | "
        f"{item['response_bytes']:,} bytes | VERIFIED"
    )

print()
print(f"JSON report: {json_path}")
print(f"Markdown report: {report_path}")

if len(results) != len(PARTS):
    raise RuntimeError("Not all requested parts were verified.")

print()
print("ALL THREE REQUESTED eCFR PARTS VERIFIED.")
print("M7 source verification is complete.")
