from pathlib import Path

def replace_once(path, old, new):
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(
            f"{path}: expected exactly one matching block, found {count}. "
            "No further changes were applied to this file."
        )
    p.write_text(text.replace(old, new), encoding="utf-8")


# 1. Extend the response schema with the exact retrieved evidence.
replace_once(
    "backend/app/schemas/regulatory_analysis.py",
    '    abstention_reason: str | None = None\n',
    '    abstention_reason: str | None = None\n'
    '    # Exact source passages used during this analysis; retained for audit.\n'
    '    retrieved_evidence: list[dict] = Field(default_factory=list)\n'
)

# 2. Add a snapshot helper and attach evidence to every post-retrieval result.
replace_once(
    "backend/app/services/regulatory_analysis.py",
    'def run_analysis(request, retriever, llm_client, model: str):\n',
    'def _evidence_snapshot(retrieved):\n'
    '    """Return JSON-serializable copies of the exact retrieved evidence."""\n'
    '    snapshot = []\n'
    '    for item in retrieved:\n'
    '        metadata = item.get("metadata") or {}\n'
    '        snapshot.append({\n'
    '            "chunk_id": item.get("chunk_id"),\n'
    '            "content": item.get("content", ""),\n'
    '            "metadata": dict(metadata),\n'
    '        })\n'
    '    return snapshot\n'
    '\n'
    '\n'
    'def _attach_retrieved_evidence(report, retrieved):\n'
    '    report.retrieved_evidence = _evidence_snapshot(retrieved)\n'
    '    return report\n'
    '\n'
    '\n'
    'def run_analysis(request, retriever, llm_client, model: str):\n'
)

replace_once(
    "backend/app/services/regulatory_analysis.py",
    '    if report.analysis_status == "abstained":\n'
    '        report.relevant_regulations = []\n'
    '        report.human_review_required = True\n'
    '        return report\n',
    '    if report.analysis_status == "abstained":\n'
    '        report.relevant_regulations = []\n'
    '        report.human_review_required = True\n'
    '        return _attach_retrieved_evidence(report, retrieved)\n'
)

replace_once(
    "backend/app/services/regulatory_analysis.py",
    '    if not report.relevant_regulations:\n'
    '        return _abstain(\n'
    '            "The model did not provide any source-backed regulatory citations.",\n'
    '            missing=report.missing_information,\n'
    '            limitations=report.limitations,\n'
    '        )\n',
    '    if not report.relevant_regulations:\n'
    '        abstained = _abstain(\n'
    '            "The model did not provide any source-backed regulatory citations.",\n'
    '            missing=report.missing_information,\n'
    '            limitations=report.limitations,\n'
    '        )\n'
    '        return _attach_retrieved_evidence(abstained, retrieved)\n'
)

replace_once(
    "backend/app/services/regulatory_analysis.py",
    '    if not valid:\n'
    '        return _abstain(\n'
    '            "Citation validation failed: " + reason,\n'
    '            missing=report.missing_information,\n'
    '            limitations=report.limitations + [\n'
    '                "The generated analysis was withheld because its citations did not pass source validation."\n'
    '            ],\n'
    '        )\n'
    '\n'
    '    report.human_review_required = True\n'
    '    return report\n',
    '    if not valid:\n'
    '        abstained = _abstain(\n'
    '            "Citation validation failed: " + reason,\n'
    '            missing=report.missing_information,\n'
    '            limitations=report.limitations + [\n'
    '                "The generated analysis was withheld because its citations did not pass source validation."\n'
    '            ],\n'
    '        )\n'
    '        return _attach_retrieved_evidence(abstained, retrieved)\n'
    '\n'
    '    report.human_review_required = True\n'
    '    return _attach_retrieved_evidence(report, retrieved)\n'
)

# 3. Save the same evidence list explicitly in the M13 offline artifact.
replace_once(
    "scripts/run_m13_offline_integration.py",
    '        "retrieved_evidence_count": client.completions.evidence_count,\n'
    '        "selected_citation_id": client.completions.selected_citation,\n'
    '        "analysis_status": report.analysis_status,\n',
    '        "retrieved_evidence_count": client.completions.evidence_count,\n'
    '        "retrieved_evidence": report_data.get("retrieved_evidence", []),\n'
    '        "selected_citation_id": client.completions.selected_citation,\n'
    '        "analysis_status": report.analysis_status,\n'
)

replace_once(
    "scripts/run_m13_offline_integration.py",
    '        f"- Retrieved evidence passages: {client.completions.evidence_count}",\n'
    '        f"- Analysis status: {report.analysis_status}",\n',
    '        f"- Retrieved evidence passages: {client.completions.evidence_count}",\n'
    '        f"- Evidence records persisted: {len(report_data.get(\"retrieved_evidence\", []))}",\n'
    '        f"- Analysis status: {report.analysis_status}",\n'
)

# 4. Make M14 consume the exact evidence saved by M13.
replace_once(
    "scripts/run_m14_citation_audit.py",
    '    # The M13 artifact does not preserve its original retrieved-evidence list.\n'
    '    # None intentionally causes a PARTIAL result, not a false PASS.\n'
    '    result = verify_report(\n'
    '        report=report,\n'
    '        retrieved_evidence=None,\n'
    '        corpus_by_id=corpus,\n'
    '        manifest=manifest,\n'
    '    )\n',
    '    # Use the exact retrieval snapshot saved by M13. Never reconstruct it\n'
    '    # from the full corpus because that would not prove retrieval membership.\n'
    '    retrieved_evidence = report.get("retrieved_evidence")\n'
    '    if retrieved_evidence is None:\n'
    '        retrieved_evidence = m13_data.get("retrieved_evidence")\n'
    '\n'
    '    result = verify_report(\n'
    '        report=report,\n'
    '        retrieved_evidence=retrieved_evidence,\n'
    '        corpus_by_id=corpus,\n'
    '        manifest=manifest,\n'
    '    )\n'
)

replace_once(
    "scripts/run_m14_citation_audit.py",
    '        "retrieved_evidence_list_available": False,\n'
    '        "important_scope_note": (\n'
    '            "This audit verifies corpus membership and source provenance. "\n'
    "            \"It cannot prove membership in M13's original retrieval result \"\n",
    '            "because that evidence list was not stored in the M13 artifact."\n'
    '        ),\n',
    '        "retrieved_evidence_list_available": retrieved_evidence is not None,\n'
    '        "retrieved_evidence_count": (\n'
    '            len(retrieved_evidence) if isinstance(retrieved_evidence, list) else None\n'
    '        ),\n'
    '        "important_scope_note": (\n'
    '            "This audit checks citation membership against the saved M13 "\n'
    '            "retrieval snapshot and the authoritative regulatory corpus."\n'
    '            if retrieved_evidence is not None else\n'
    '            "The M13 artifact has no retrieval snapshot; retrieval membership "\n'
    '            "cannot be established and the result must remain PARTIAL."\n'
    '        ),\n'
)

replace_once(
    "scripts/run_m14_citation_audit.py",
    '        f"- Retrieval membership checked: {result[\\'retrieval_membership_checked\\']}",\n'
    '        "",\n',
    '        f"- Retrieval membership checked: {result[\\'retrieval_membership_checked\\']}",\n'
    '        f"- Retrieved evidence records: {output[\\'retrieved_evidence_count\\']}",\n'
    '        "",\n'
)

# 5. Add a regression test that proves M13 preserves exact retrieved evidence.
p = Path("tests/test_m13_regulatory_analysis.py")
test_text = p.read_text(encoding="utf-8-sig")
test = '''

def test_m13_preserves_exact_retrieved_evidence_for_m14_audit():
    retrieved = evidence()
    report = run_analysis(
        request(),
        FakeRetriever(retrieved),
        FakeClient(json.dumps(valid_model_output())),
        "test-model",
    )

    assert len(report.retrieved_evidence) == 1
    saved = report.retrieved_evidence[0]
    assert saved["chunk_id"] == retrieved[0]["chunk_id"]
    assert saved["content"] == retrieved[0]["content"]
    assert saved["metadata"] == retrieved[0]["metadata"]
'''
if "test_m13_preserves_exact_retrieved_evidence_for_m14_audit" in test_text:
    raise RuntimeError("M13 evidence persistence test already exists; inspect before rerunning.")
p.write_text(test_text + test, encoding="utf-8")

print("M13/M14 evidence-persistence changes applied.")
