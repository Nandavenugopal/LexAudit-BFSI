import json
from datetime import datetime, timezone
from pathlib import Path

from compliance.validator import load_corpus, load_manifest, verify_report


ROOT = Path(__file__).resolve().parents[1]
CHUNKS = ROOT / "data/regulatory/processed/ecfr_regulatory_chunks.jsonl"
MANIFEST = ROOT / "artifacts/regulatory/m8_chunking_manifest.json"
M13_REPORT = ROOT / "artifacts/regulatory/m13/m13_offline_integration.json"

OUTPUT_JSON = ROOT / "artifacts/regulatory/m14/m14_m13_corpus_audit.json"
OUTPUT_MD = ROOT / "docs/regulatory/m14_citation_verification_report.md"


def main():
    print("=" * 68)
    print("LEXAUDIT-BFSI — M14 REGULATORY CITATION VERIFICATION")
    print("=" * 68)

    for path in (CHUNKS, MANIFEST, M13_REPORT):
        if not path.is_file():
            raise FileNotFoundError(f"Required M14 input not found: {path}")

    corpus = load_corpus(CHUNKS)
    manifest = load_manifest(MANIFEST)

    with M13_REPORT.open("r", encoding="utf-8-sig") as handle:
        m13_data = json.load(handle)

    report = m13_data.get("report")
    if not isinstance(report, dict):
        raise ValueError("M13 integration artifact has no report object.")

    # Verify against the exact retrieval records saved by M13.
    retrieved_evidence = m13_data.get("retrieved_evidence")

    result = verify_report(
        report=report,
        retrieved_evidence=retrieved_evidence,
        corpus_by_id=corpus,
        manifest=manifest,
    )

    output = {
        "milestone": "M14",
        "audit_type": "m13_report_against_authoritative_corpus",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "m13_test_type": m13_data.get("test_type"),
        "m13_provider": m13_data.get("provider"),
        "m13_live_openai_api_called": m13_data.get("live_openai_api_called"),
        "retrieved_evidence_list_available": retrieved_evidence is not None,
        "retrieved_evidence_count": (
            len(retrieved_evidence)
            if isinstance(retrieved_evidence, list)
            else None
        ),
        "important_scope_note": (
            "This audit checks citation membership against the exact saved "
            "M13 retrieval snapshot and the authoritative regulatory corpus."
            if retrieved_evidence is not None
            else
            "The M13 artifact has no retrieval snapshot; retrieval membership "
            "cannot be established and the result must remain PARTIAL."
        ),
        "result": result,
    }

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_MD.parent.mkdir(parents=True, exist_ok=True)

    OUTPUT_JSON.write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    lines = [
        "# M14 — Regulatory Citation Verification Report",
        "",
        f"- Validation status: **{result['validation_status']}**",
        f"- Valid: **{result['valid']}**",
        f"- Corpus chunks loaded: {result['corpus_chunk_count']}",
        f"- Corpus snapshot: {result['corpus_snapshot_date']}",
        f"- Citations in M13 report: {result['citation_count']}",
        f"- Citations verified against corpus: {result['verified_citation_count']}",
        f"- Retrieval membership checked: {result['retrieval_membership_checked']}",
        f"- Retrieved evidence records: {output['retrieved_evidence_count']}",
        "",
        "## Scope and limitation",
        "",
        output["important_scope_note"],
        "",
        "The M13 integration used a mock LLM provider. This audit does not "
        "represent a live language-model evaluation or a legal determination.",
        "",
        "## Verified citation records",
        "",
    ]

    for item in result["checked_citations"]:
        lines.extend([
            f"- **{item['citation_id']}** — {item['section']}",
            f"  - Source: {item['source_url']}",
            f"  - Snapshot: {item['snapshot_date']}",
            f"  - SHA-256: `{item['source_sha256']}`",
            f"  - Corpus membership: {item['corpus_membership']}",
            f"  - Retrieval membership: {item['retrieval_membership']}",
        ])

    lines.extend(["", "## Errors", ""])
    if result["errors"]:
        lines.extend(f"- {error}" for error in result["errors"])
    else:
        lines.append("- None.")

    lines.extend(["", "## Warnings", ""])
    if result["warnings"]:
        lines.extend(f"- {warning}" for warning in result["warnings"])
    else:
        lines.append("- None.")

    lines.extend([
        "",
        "## Interpretation",
        "",
        "A PARTIAL result means the citation passed the available corpus and "
        "provenance checks, but the original retrieval list was unavailable. "
        "A PASS requires the exact retrieved-evidence list and successful "
        "membership checks. A FAIL means one or more validation checks failed.",
        "",
    ])

    OUTPUT_MD.write_text("\n".join(lines), encoding="utf-8")

    print(f"Corpus chunks loaded: {result['corpus_chunk_count']}")
    print(f"M8 snapshot: {result['corpus_snapshot_date']}")
    print(f"Citations checked: {result['citation_count']}")
    print(f"Citations verified: {result['verified_citation_count']}")
    print(f"Retrieval membership checked: {result['retrieval_membership_checked']}")
    print(f"Validation status: {result['validation_status']}")
    print(f"Errors: {len(result['errors'])}")
    print(f"Warnings: {len(result['warnings'])}")
    print(f"\nJSON report: {OUTPUT_JSON}")
    print(f"Markdown report: {OUTPUT_MD}")

    if not result["valid"]:
        raise SystemExit("M14 corpus audit failed. Review the validation report.")

    print("\nM14 CORPUS AUDIT COMPLETED.")
    if result["validation_status"] == "PARTIAL":
        print(
            "NOTE: PARTIAL means retrieval membership could not be fully "
            "established. Inspect the warnings in the audit report."
        )


if __name__ == "__main__":
    main()
