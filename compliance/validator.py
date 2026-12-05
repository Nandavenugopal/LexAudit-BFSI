"""Independent M14 regulatory citation and provenance validator."""

import json
from pathlib import Path

from compliance.citations import (
    extract_part_number,
    is_official_ecfr_url,
    normalize_text,
)


class CorpusValidationError(ValueError):
    """Raised when the regulatory corpus cannot be safely indexed."""


def load_corpus(chunks_path):
    """Load the authoritative chunk corpus and reject malformed/duplicate IDs."""
    chunks_path = Path(chunks_path)

    if not chunks_path.is_file():
        raise FileNotFoundError(f"Regulatory chunk file not found: {chunks_path}")

    indexed = {}

    with chunks_path.open("r", encoding="utf-8-sig") as handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                continue

            try:
                item = json.loads(line)
            except json.JSONDecodeError as exc:
                raise CorpusValidationError(
                    f"Invalid JSON on corpus line {line_number}: {exc}"
                ) from exc

            if not isinstance(item, dict):
                raise CorpusValidationError(
                    f"Corpus line {line_number} is not a JSON object."
                )

            chunk_id = item.get("chunk_id")
            if not isinstance(chunk_id, str) or not chunk_id.strip():
                raise CorpusValidationError(
                    f"Corpus line {line_number} has no valid chunk_id."
                )

            if chunk_id in indexed:
                raise CorpusValidationError(
                    f"Duplicate chunk_id in corpus: {chunk_id}"
                )

            indexed[chunk_id] = item

    if not indexed:
        raise CorpusValidationError("The regulatory corpus contains no chunks.")

    return indexed


def load_manifest(manifest_path):
    """Load and minimally validate the M8 corpus manifest."""
    manifest_path = Path(manifest_path)

    if not manifest_path.is_file():
        raise FileNotFoundError(f"M8 manifest not found: {manifest_path}")

    with manifest_path.open("r", encoding="utf-8-sig") as handle:
        manifest = json.load(handle)

    if not isinstance(manifest, dict):
        raise CorpusValidationError("M8 manifest must be a JSON object.")

    if not manifest.get("snapshot_date"):
        raise CorpusValidationError("M8 manifest has no snapshot_date.")

    if not isinstance(manifest.get("parts"), dict):
        raise CorpusValidationError("M8 manifest has no valid parts mapping.")

    return manifest


def _as_dict(report):
    if hasattr(report, "model_dump"):
        return report.model_dump()
    if isinstance(report, dict):
        return report
    raise TypeError("report must be a dictionary or Pydantic model.")


def verify_report(
    report,
    retrieved_evidence,
    corpus_by_id,
    manifest,
):
    """
    Verify report citations against the corpus and, when supplied,
    the exact retrieved-evidence list.

    retrieved_evidence=None means retrieval membership cannot be established.
    """
    report = _as_dict(report)
    errors = []
    warnings = []
    checked = []

    if not isinstance(corpus_by_id, dict) or not corpus_by_id:
        raise ValueError("corpus_by_id must be a non-empty chunk dictionary.")

    if not isinstance(manifest, dict):
        raise ValueError("manifest must be a dictionary.")

    status = report.get("analysis_status")
    citations = report.get("relevant_regulations")

    if status not in {"completed", "abstained"}:
        errors.append("Report has an invalid or missing analysis_status.")

    if not isinstance(citations, list):
        errors.append("relevant_regulations must be a list.")
        citations = []

    if status == "completed" and not citations:
        errors.append("Completed report has no citations: missing-citation failure.")

    if status == "abstained" and citations:
        errors.append("Abstained report must not contain regulatory citations.")

    retrieved_by_id = None

    if retrieved_evidence is None:
        warnings.append(
            "Retrieval membership was not checked: the supplied report does not "
            "contain its original retrieved-evidence list."
        )
    elif not isinstance(retrieved_evidence, list):
        errors.append("retrieved_evidence must be a list or None.")
        retrieved_by_id = {}
    else:
        retrieved_by_id = {}
        for item in retrieved_evidence:
            if not isinstance(item, dict):
                errors.append("Retrieved evidence contains a non-object item.")
                continue
            item_id = item.get("chunk_id")
            if not isinstance(item_id, str) or not item_id:
                errors.append("Retrieved evidence contains an item without chunk_id.")
                continue
            if item_id in retrieved_by_id:
                errors.append(f"Duplicate retrieved evidence ID: {item_id}")
            retrieved_by_id[item_id] = item

    snapshot_date = manifest.get("snapshot_date")
    parts = manifest.get("parts") or {}

    for position, citation in enumerate(citations):
        prefix = f"Citation {position + 1}"
        if not isinstance(citation, dict):
            errors.append(f"{prefix} is not a JSON object.")
            continue

        citation_id = citation.get("citation_id")
        section = citation.get("section")
        quote = citation.get("evidence_quote")

        if not isinstance(citation_id, str) or not citation_id.strip():
            errors.append(f"{prefix} has a missing or invalid citation_id.")
            continue

        source = corpus_by_id.get(citation_id)
        if source is None:
            errors.append(
                f"{prefix} uses unknown/fabricated chunk ID: {citation_id}"
            )
            continue

        if retrieved_by_id is not None:
            retrieved_source = retrieved_by_id.get(citation_id)
            if retrieved_source is None:
                errors.append(
                    f"{prefix} is in the corpus but not in the supplied "
                    f"retrieval result: {citation_id}"
                )
                continue
        else:
            retrieved_source = None

        source_section = source.get("cfr_citation")
        if not isinstance(section, str) or not isinstance(source_section, str):
            errors.append(f"{prefix} has missing CFR section metadata.")
        elif section.strip() != source_section.strip():
            errors.append(
                f"{prefix} section mismatch: report={section!r}, "
                f"corpus={source_section!r}."
            )

        source_url = source.get("source_url")
        if not is_official_ecfr_url(source_url):
            errors.append(
                f"{prefix} has an invalid or non-official eCFR source URL."
            )

        source_snapshot = source.get("snapshot_date")
        if source_snapshot != snapshot_date:
            errors.append(
                f"{prefix} snapshot mismatch: chunk={source_snapshot!r}, "
                f"manifest={snapshot_date!r}."
            )

        part_number = extract_part_number(source_section)
        part_manifest = parts.get(part_number) if part_number else None

        if not part_manifest:
            errors.append(
                f"{prefix} CFR part cannot be matched to the M8 manifest."
            )
        else:
            expected_hash = part_manifest.get("source_sha256")
            actual_hash = source.get("source_sha256")

            if not expected_hash or not actual_hash:
                errors.append(f"{prefix} is missing source SHA-256 provenance.")
            elif actual_hash != expected_hash:
                errors.append(
                    f"{prefix} source SHA-256 does not match the M8 part manifest."
                )

        if not isinstance(quote, str) or not quote.strip():
            errors.append(f"{prefix} has an empty or invalid evidence_quote.")
        else:
            source_content = source.get("content", "")
            if normalize_text(quote) not in normalize_text(source_content):
                errors.append(
                    f"{prefix} evidence quote is not present in the stored source chunk."
                )

        if retrieved_source is not None:
            retrieved_metadata = retrieved_source.get("metadata") or {}
            retrieved_content = retrieved_source.get("content", "")

            retrieved_section = retrieved_metadata.get("cfr_citation")
            if retrieved_section and retrieved_section != source_section:
                errors.append(
                    f"{prefix} retrieved section metadata conflicts with the corpus."
                )

            if retrieved_content and (
                normalize_text(quote) not in normalize_text(retrieved_content)
            ):
                errors.append(
                    f"{prefix} quote is not present in the retrieved evidence content."
                )

        checked.append({
            "citation_id": citation_id,
            "section": source_section,
            "source_url": source_url,
            "snapshot_date": source_snapshot,
            "source_sha256": source.get("source_sha256"),
            "corpus_membership": True,
            "retrieval_membership": (
                retrieved_by_id is not None
                and citation_id in retrieved_by_id
            ),
        })

    valid = not errors
    retrieval_checked = retrieved_by_id is not None

    if valid and retrieval_checked:
        validation_status = "PASS"
    elif valid:
        validation_status = "PARTIAL"
    else:
        validation_status = "FAIL"

    return {
        "valid": valid,
        "validation_status": validation_status,
        "retrieval_membership_checked": retrieval_checked,
        "citation_count": len(citations),
        "verified_citation_count": len(checked),
        "errors": errors,
        "warnings": warnings,
        "checked_citations": checked,
        "corpus_chunk_count": len(corpus_by_id),
        "corpus_snapshot_date": snapshot_date,
        "corpus_manifest_milestone": manifest.get("milestone"),
    }
