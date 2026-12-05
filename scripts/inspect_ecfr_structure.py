from pathlib import Path
from collections import Counter
from lxml import etree
import json

RAW_DIR = Path("data/regulatory/raw")
PARTS = ["1005", "1022", "1026"]

def local_name(element):
    return etree.QName(element).localname

def clean_text(element):
    return " ".join(" ".join(element.itertext()).split())

def inspect_element(element, depth=0, max_depth=7):
    if depth > max_depth:
        return

    tag = local_name(element)
    attrs = dict(element.attrib)
    text = clean_text(element)

    if tag.startswith("DIV") or tag in {
        "HEAD", "P", "I", "E", "FP", "CITA", "REF"
    }:
        snippet = text[:220]
        print(
            "  " * depth
            + f"<{tag}> "
            + f"attrs={attrs} "
            + f"text={snippet!r}"
        )

    for child in element:
        if isinstance(child.tag, str):
            inspect_element(child, depth + 1, max_depth)

profiles = {}

for part in PARTS:
    path = RAW_DIR / f"title_12_part_{part}_2026-11-24.xml"

    if not path.exists():
        raise FileNotFoundError(f"Missing verified XML: {path}")

    parser = etree.XMLParser(
        resolve_entities=False,
        no_network=True,
        recover=False,
        huge_tree=True
    )
    root = etree.parse(str(path), parser).getroot()

    sections = [
        node for node in root.iter()
        if local_name(node) == "DIV8"
        and node.get("TYPE") == "SECTION"
    ]

    print("\n" + "=" * 75)
    print(f"PART {part} — XML HIERARCHY INSPECTION")
    print("=" * 75)
    print(f"Total sections: {len(sections)}")

    selected = sections[:3]
    tag_counts = Counter()
    section_profiles = []

    for index, section in enumerate(selected, start=1):
        print("\n" + "-" * 75)
        print(
            f"SECTION {index}: {section.get('N')} "
            f"| {clean_text(section.find('HEAD')) if section.find('HEAD') is not None else '(no direct HEAD)'}"
        )

        for node in section.iter():
            if isinstance(node.tag, str):
                tag_counts[local_name(node)] += 1

        inspect_element(section)

        section_profiles.append({
            "section_number": section.get("N"),
            "attributes": dict(section.attrib),
            "text_length": len(clean_text(section)),
            "direct_children": [
                {
                    "tag": local_name(child),
                    "attributes": dict(child.attrib),
                    "text_preview": clean_text(child)[:300]
                }
                for child in section
                if isinstance(child.tag, str)
            ]
        })

    profiles[part] = {
        "source_file": str(path),
        "section_count": len(sections),
        "inspected_sections": section_profiles,
        "tag_counts_in_inspected_sections": dict(tag_counts)
    }

    print("\nElement counts across inspected sections:")
    for tag, count in sorted(tag_counts.items()):
        print(f"  {tag}: {count}")

output = Path("artifacts/regulatory/m8_xml_structure_profile.json")
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(
    json.dumps(profiles, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

print("\n" + "=" * 75)
print("XML STRUCTURE INSPECTION COMPLETE")
print(f"Saved profile: {output.resolve()}")
print("No source XML or model artifacts were modified.")
