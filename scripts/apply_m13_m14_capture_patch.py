from pathlib import Path


def replace_once(path, old, new):
    file_path = Path(path)
    original = file_path.read_text(encoding="utf-8-sig")

    count = original.count(old)
    if count != 1:
        raise RuntimeError(
            f"{path}: expected one matching block, found {count}. "
            "File was not changed."
        )

    updated = original.replace(old, new, 1)
    file_path.write_text(updated, encoding="utf-8")


# Capture the exact results returned by the real hybrid retriever.
replace_once(
    "scripts/run_m13_offline_integration.py",
    "\ndef main():\n",
    '''

class CapturingRetriever:
    """Capture the exact retrieval records without changing retrieval behavior."""

    def __init__(self, inner):
        self.inner = inner
        self.results = []

    @property
    def chunks(self):
        return self.inner.chunks

    def search(self, *args, **kwargs):
        self.results = self.inner.search(*args, **kwargs)
        return self.results


def main():
'''
)

replace_once(
    "scripts/run_m13_offline_integration.py",
    '''    client = FakeClient()

    print("\\nRunning M13 with real retrieval and mocked language model...")
    report = run_analysis(
        request=request,
        retriever=retriever,
''',
    '''    client = FakeClient()
    capturing_retriever = CapturingRetriever(retriever)

    print("\\nRunning M13 with real retrieval and mocked language model...")
    report = run_analysis(
        request=request,
        retriever=capturing_retriever,
'''
)

replace_once(
    "scripts/run_m13_offline_integration.py",
    '''    report_data = report.model_dump(mode="json")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
''',
    '''    report_data = report.model_dump(mode="json")

    # Preserve the exact retrieval output used by this analysis.
    retrieved_snapshot = [
        {
            "chunk_id": item.get("chunk_id"),
            "content": item.get("content", ""),
            "metadata": dict(item.get("metadata") or {}),
        }
        for item in capturing_retriever.results
    ]

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
'''
)

replace_once(
    "scripts/run_m13_offline_integration.py",
    '''        "retrieved_evidence_count": client.completions.evidence_count,
        "selected_citation_id": client.completions.selected_citation,
''',
    '''        "retrieved_evidence_count": client.completions.evidence_count,
        "retrieved_evidence": retrieved_snapshot,
        "selected_citation_id": client.completions.selected_citation,
'''
)

replace_once(
    "scripts/run_m13_offline_integration.py",
    '''        f"- Retrieved evidence passages: {client.completions.evidence_count}",
        f"- Analysis status: {report.analysis_status}",
''',
    '''        f"- Retrieved evidence passages: {client.completions.evidence_count}",
        f"- Evidence records persisted: {len(retrieved_snapshot)}",
        f"- Analysis status: {report.analysis_status}",
'''
)

# Make M14 verify the saved retrieval snapshot.
replace_once(
    "scripts/run_m14_citation_audit.py",
    '''    # The M13 artifact does not preserve its original retrieved-evidence list.
    # None intentionally causes a PARTIAL result, not a false PASS.
    result = verify_report(
        report=report,
        retrieved_evidence=None,
        corpus_by_id=corpus,
        manifest=manifest,
    )
''',
    '''    # Verify against the exact retrieval records saved by M13.
    retrieved_evidence = m13_data.get("retrieved_evidence")

    result = verify_report(
        report=report,
        retrieved_evidence=retrieved_evidence,
        corpus_by_id=corpus,
        manifest=manifest,
    )
'''
)

replace_once(
    "scripts/run_m14_citation_audit.py",
    '''        "retrieved_evidence_list_available": False,
        "important_scope_note": (
            "This audit verifies corpus membership and source provenance. "
            "It cannot prove membership in M13's original retrieval result "
            "because that evidence list was not stored in the M13 artifact."
        ),
''',
    '''        "retrieved_evidence_list_available": retrieved_evidence is not None,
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
'''
)

replace_once(
    "scripts/run_m14_citation_audit.py",
    '''        f"- Retrieval membership checked: {result['retrieval_membership_checked']}",
        "",
''',
    '''        f"- Retrieval membership checked: {result['retrieval_membership_checked']}",
        f"- Retrieved evidence records: {output['retrieved_evidence_count']}",
        "",
'''
)

replace_once(
    "scripts/run_m14_citation_audit.py",
    '''            "NOTE: PARTIAL is expected because M13 did not persist its "
            "original retrieved-evidence list."
''',
    '''            "NOTE: PARTIAL means retrieval membership could not be fully "
            "established. Inspect the warnings in the audit report."
'''
)

print("M13 evidence capture and M14 audit changes applied.")
