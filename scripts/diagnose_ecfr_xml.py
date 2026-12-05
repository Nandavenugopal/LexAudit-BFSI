from pathlib import Path
import requests
from lxml import etree
import json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts" / "regulatory"
OUT.mkdir(parents=True, exist_ok=True)

BASE = "https://www.ecfr.gov/api/versioner/v1"
DATE = "2026-11-24"
PART = "1005"

url = f"{BASE}/full/{DATE}/title-12.xml"

print("=" * 65)
print("LEXAUDIT-BFSI — eCFR XML STRUCTURE DIAGNOSTIC")
print("=" * 65)

response = requests.get(
    url,
    params={"part": PART},
    headers={"User-Agent": "LexAudit-BFSI/1.0"},
    timeout=180
)

print("\nHTTP status:", response.status_code)
print("Final URL:", response.url)
print("Content-Type:", response.headers.get("Content-Type"))
print("Response bytes:", len(response.content))

response.raise_for_status()

parser = etree.XMLParser(
    resolve_entities=False,
    no_network=True,
    recover=False,
    huge_tree=True
)
root = etree.fromstring(response.content, parser=parser)

print("\nRoot element:", etree.QName(root).localname)
print("Root attributes:", dict(root.attrib))

# Inspect all DIV5 elements and their attributes.
div5_nodes = root.xpath(".//*[local-name()='DIV5']")

print("\nDIV5 node count:", len(div5_nodes))
print("\nFirst 40 DIV5 nodes:")

for node in div5_nodes[:40]:
    head = node.xpath("./*[local-name()='HEAD']")
    heading = " ".join(head[0].itertext()).strip() if head else ""

    print({
        "attributes": dict(node.attrib),
        "heading": heading[:160]
    })

# Search for the requested part in any division node.
matches = []

for node in root.xpath(".//*[starts-with(local-name(), 'DIV')]"):
    attrs = dict(node.attrib)
    text = " ".join(node.itertext()).strip()

    if (
        attrs.get("N", "").strip() == PART
        or attrs.get("TYPE", "").upper() == "PART"
        and PART in text[:300]
    ):
        matches.append({
            "element": etree.QName(node).localname,
            "attributes": attrs,
            "text_preview": text[:300]
        })

print("\nRequested part matches:")
print(json.dumps(matches[:10], indent=2))

# Show section-like elements and their attributes.
section_nodes = root.xpath(
    ".//*[local-name()='DIV8' or local-name()='SECTION']"
)

print("\nSection-like node count:", len(section_nodes))

for node in section_nodes[:12]:
    print({
        "element": etree.QName(node).localname,
        "attributes": dict(node.attrib)
    })

# Save the actual response for further inspection.
output = OUT / f"ecfr_title12_part_{PART}_diagnostic.xml"
output.write_bytes(response.content)

summary = {
    "date": DATE,
    "requested_part": PART,
    "status": response.status_code,
    "final_url": response.url,
    "content_type": response.headers.get("Content-Type"),
    "response_bytes": len(response.content),
    "root": etree.QName(root).localname,
    "div5_count": len(div5_nodes),
    "section_like_count": len(section_nodes),
    "requested_part_matches": matches[:10],
    "diagnostic_xml": str(output.relative_to(ROOT))
}

(OUT / "m7_xml_diagnostic.json").write_text(
    json.dumps(summary, indent=2),
    encoding="utf-8"
)

print("\nSaved XML:", output)
print("Saved diagnostic:", OUT / "m7_xml_diagnostic.json")
print("\nDiagnostic completed. No parser assumptions were changed.")
