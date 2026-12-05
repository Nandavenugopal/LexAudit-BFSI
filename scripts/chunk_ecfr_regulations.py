
from pathlib import Path
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import date

SNAPSHOT_DATE = "2026-11-24"
TITLE_NUMBER = "12"
MAX_CHARS = 3500

PARTS = {
    "1005": {
        "name": "Regulation E",
        "file": "title_12_part_1005_2026-11-24.xml",
    },
    "1022": {
        "name": "Regulation V",
        "file": "title_12_part_1022_2026-11-24.xml",
    },
    "1026": {
        "name": "Regulation Z",
        "file": "title_12_part_1026_2026-11-24.xml",
    },
}

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "regulatory" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "regulatory" / "processed"
ARTIFACT_DIR = PROJECT_ROOT / "artifacts" / "regulatory"
DOC_DIR = PROJECT_ROOT / "docs" / "regulatory"

OUTPUT_FILE = PROCESSED_DIR / "ecfr_regulatory_chunks.jsonl"
MANIFEST_FILE = ARTIFACT_DIR / "m8_chunking_manifest.json"
REPORT_FILE = DOC_DIR / "m8_regulatory_chunking_report.md"


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def element_text(element):
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split())


def paragraph_label(text):
    match = re.match(
        r"^\s*((?:\([A-Za-z0-9]+\))+)",
        text or ""
    )
    return match.group(1) if match else None


def group_paragraphs(paragraphs, max_chars=MAX_CHARS):
    groups = []
    current_group = []
    current_size = 0

    for paragraph in paragraphs:
        text = paragraph.get("text", "")
        label = paragraph.get("label") or ""
        paragraph_size = len(text) + len(label) + 4

        if current_group and current_size + paragraph_size > max_chars:
            groups.append(current_group)
            current_group = []
            current_size = 0

        current_group.append(paragraph)
        current_size += paragraph_size

        # An oversized paragraph remains intact in its own chunk.
        if paragraph_size > max_chars:
            groups.append(current_group)
            current_group = []
            current_size = 0

    if current_group:
        groups.append(current_group)

    return groups


def make_chunk(
    part_number,
    regulation_name,
    section,
    paragraph_group,
    chunk_index,
    source_hash
):
    section_number = section["section_number"]
    heading = section["heading"]

    paragraph_text = "\n".join(
        item["text"] for item in paragraph_group
    )

    content = f"{heading}\n\n{paragraph_text}".strip()

    citation = f"{TITLE_NUMBER} CFR {section_number}"

    identity_text = (
        f"{source_hash}|{citation}|{chunk_index}|{content}"
    )
    chunk_id = hashlib.sha256(
        identity_text.encode("utf-8")
    ).hexdigest()

    source_url = (
        f"https://www.ecfr.gov/on/{SNAPSHOT_DATE}"
        f"/title-{TITLE_NUMBER}/section-{section_number}"
    )

    return {
        "chunk_id": chunk_id,
        "title_number": TITLE_NUMBER,
        "title_name": "Banks and Banking",
        "part_number": str(part_number),
        "regulation_name": regulation_name,
        "section_number": section_number,
        "cfr_citation": citation,
        "section_heading": heading,
        "paragraph_labels": [
            item["label"]
            for item in paragraph_group
            if item.get("label")
        ],
        "content": content,
        "source_url": source_url,
        "snapshot_date": SNAPSHOT_DATE,
        "effective_date": None,
        "amendment_history": section.get(
            "amendment_history", []
        ),
        "hierarchy": section.get("hierarchy", {}),
        "chunk_index": chunk_index,
        "source_sha256": source_hash,
    }


def extract_sections(xml_path):
    tree = ET.parse(xml_path)
    root = tree.getroot()

    if root.tag != "DIV5" or root.attrib.get("TYPE") != "PART":
        raise ValueError(
            f"Unexpected XML root in {xml_path.name}: "
            f"{root.tag} {root.attrib}"
        )

    sections = []

    for element in root.iter("DIV8"):
        if element.attrib.get("TYPE") != "SECTION":
            continue

        section_number = element.attrib.get("N")
        if not section_number:
            continue

        heading = ""
        paragraphs = []
        amendment_history = []

        for child in list(element):
            if child.tag == "HEAD":
                heading = element_text(child)

            elif child.tag == "P":
                text = element_text(child)
                if text:
                    paragraphs.append({
                        "text": text,
                        "label": paragraph_label(text),
                    })

            elif child.tag == "CITA":
                citation_text = element_text(child)
                if citation_text:
                    amendment_history.append(citation_text)

        if not heading:
            heading = f"§ {section_number}"

        if not paragraphs:
            if "[Reserved]" in heading:
                paragraphs.append({
                    "text": "[Reserved]",
                    "label": None
                    })
            else:
                continue

        sections.append({
            "section_number": section_number,
            "heading": heading,
            "paragraphs": paragraphs,
            "amendment_history": amendment_history,
            "hierarchy": {
                "path": (
                    f"/title-{TITLE_NUMBER}/part-"
                    f"{root.attrib.get('N', '')}/"
                    f"section-{section_number}"
                )
            },
        })

    return sections


def main():
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    DOC_DIR.mkdir(parents=True, exist_ok=True)

    all_chunks = []
    part_manifest = {}

    print("=" * 65)
    print("M8 — eCFR REGULATORY PARAGRAPH-AWARE CHUNKING")
    print("=" * 65)

    for part_number, config in PARTS.items():
        xml_path = RAW_DIR / config["file"]

        if not xml_path.exists():
            raise FileNotFoundError(
                f"Missing source XML: {xml_path}"
            )

        source_hash = sha256_file(xml_path)
        sections = extract_sections(xml_path)
        part_chunks = []

        for section in sections:
            groups = group_paragraphs(
                section["paragraphs"],
                max_chars=MAX_CHARS
            )

            for chunk_index, group in enumerate(groups):
                chunk = make_chunk(
                    part_number,
                    config["name"],
                    section,
                    group,
                    chunk_index,
                    source_hash
                )
                part_chunks.append(chunk)

        all_chunks.extend(part_chunks)

        part_manifest[part_number] = {
            "regulation_name": config["name"],
            "source_file": config["file"],
            "source_sha256": source_hash,
            "section_count": len(sections),
            "chunk_count": len(part_chunks),
        }

        print(
            f"Part {part_number} ({config['name']}): "
            f"{len(sections)} sections, "
            f"{len(part_chunks)} chunks"
        )

    if len(all_chunks) == 0:
        raise RuntimeError("No regulatory chunks were generated.")

    chunk_ids = [chunk["chunk_id"] for chunk in all_chunks]

    if len(chunk_ids) != len(set(chunk_ids)):
        raise RuntimeError("Duplicate chunk IDs detected.")

    if any(not chunk["content"].strip() for chunk in all_chunks):
        raise RuntimeError("Empty chunk content detected.")

    expected_sections = {
        "1005": 27,
        "1022": 45,
        "1026": 59,
    }

    actual_sections = {
        part: info["section_count"]
        for part, info in part_manifest.items()
    }

    if actual_sections != expected_sections:
        raise RuntimeError(
            f"Section count mismatch. Expected {expected_sections}; "
            f"got {actual_sections}"
        )

    with OUTPUT_FILE.open("w", encoding="utf-8") as output:
        for chunk in all_chunks:
            output.write(
                json.dumps(chunk, ensure_ascii=False) + "\n"
            )

    manifest = {
        "milestone": "M8",
        "snapshot_date": SNAPSHOT_DATE,
        "generated_date": date.today().isoformat(),
        "title_number": TITLE_NUMBER,
        "title_name": "Banks and Banking",
        "chunking_strategy": "Paragraph-aware; paragraphs are never split",
        "max_chars": MAX_CHARS,
        "overlap": False,
        "total_sections": sum(actual_sections.values()),
        "total_chunks": len(all_chunks),
        "unique_chunk_ids": len(set(chunk_ids)),
        "parts": part_manifest,
        "output_file": str(
            OUTPUT_FILE.relative_to(PROJECT_ROOT)
        ),
    }

    MANIFEST_FILE.write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8"
    )

    report_lines = [
        "# M8 — Regulatory Document Chunking Report",
        "",
        f"- eCFR snapshot date: {SNAPSHOT_DATE}",
        "- Source: official eCFR XML files verified in M7",
        "- Title: 12 — Banks and Banking",
        "- Chunking: paragraph-aware",
        f"- Maximum target chunk size: {MAX_CHARS} characters",
        "- Paragraph splitting: disabled",
        "- Overlap: disabled",
        f"- Total sections: {manifest['total_sections']}",
        f"- Total chunks: {manifest['total_chunks']}",
        f"- Unique chunk IDs: {manifest['unique_chunk_ids']}",
        "",
        "## Part-level results",
        "",
        "| Part | Regulation | Sections | Chunks |",
        "|---|---|---:|---:|",
    ]

    for part, info in part_manifest.items():
        report_lines.append(
            f"| {part} | {info['regulation_name']} | "
            f"{info['section_count']} | {info['chunk_count']} |"
        )

    report_lines.extend([
        "",
        "## Metadata preserved",
        "",
        "- CFR citation and section heading",
        "- Paragraph labels",
        "- Source URL and source SHA-256",
        "- eCFR snapshot date",
        "- Amendment history where present in source XML",
        "- Hierarchy path",
        "- Effective date is null because it is not independently "
        "extracted by this script.",
        "",
        "## Scope limitation",
        "",
        "Chunks are generated from DIV8 section elements and their "
        "direct paragraph children. Appendices and other material "
        "outside these section elements are not included.",
        "",
        "No embeddings, retrieval scores, legal conclusions, or "
        "model-generated interpretations are created in M8.",
    ])

    REPORT_FILE.write_text(
        "\n".join(report_lines) + "\n",
        encoding="utf-8"
    )

    print("\nM8 OUTPUTS")
    print(f"Chunks:   {OUTPUT_FILE}")
    print(f"Manifest: {MANIFEST_FILE}")
    print(f"Report:   {REPORT_FILE}")
    print(f"\nTotal sections: {manifest['total_sections']}")
    print(f"Total chunks:   {manifest['total_chunks']}")
    print("M8 chunk generation completed successfully.")


if __name__ == "__main__":
    main()
