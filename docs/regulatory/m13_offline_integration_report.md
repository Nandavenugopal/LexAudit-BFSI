# M13 Offline Integration Test

- Test type: Real regulatory retrieval with mocked LLM
- Live OpenAI API called: No
- Regulatory corpus chunks: 457
- Retrieved evidence passages: 8
- Evidence records persisted: 8
- Analysis status: completed
- Validated citations: 1
- Human review required: True

## Analysis output

Offline integration test: retrieved regulatory evidence was passed through the M13 analysis pipeline.

## Citations

- **12 CFR 1005.14**
  - Citation ID: `e5acd49c127163ceef3b490a21ac8ca44ab66e8433407a73df7c3715eb1af3a7`
  - Evidence: § 1005.14 Electronic fund transfer service provider not holding consumer's account.

(c) Compliance by account-holding institution. The account-holding institution need not comply with the requirements of the Act and thi

## Limitations

- The language-model response was mocked.
- This test does not establish legal correctness.
- Live provider integration remains to be tested when API credits are available.
