# PolicyPilot implementation plan

## 1. Project structure

- `README.md`
- `.env.example`
- `config.py` — environment loading and timeout/provider validation
- `llm_client.py` — unified OpenAI, Azure OpenAI, Claude, and Ollama client
- `documents.py` — text/JSON loading and parsing
- `tools.py` — claim document checker, deductible calculator, and underwriting referral checker
- `evidence.py` — policy/general evidence filtering
- `assistant.py` — orchestration and trace generation
- `main.py` — CLI entry point
- `tests/` — fake-client tests and optional live tests
- `examples/` — sample documents and sample queries
- `report.md` — project report

## 2. Configuration and provider selection

- Load `.env` manually or with a lightweight project helper that never overwrites environment variables already set by the process.
- Keep all secrets and deployment-specific settings in `.env`; commit only `.env.example`.
- Provider credentials and settings:
  - OpenAI: API key, model, optional base URL.
  - Azure OpenAI: API key, endpoint, deployment name, API version.
  - Claude: API key, model, optional base URL.
  - Ollama: optional base URL and model.
- Validate timeout as a positive finite number. Raise a clear configuration error if it is missing, zero, negative, non-numeric, or otherwise invalid.
- Provider selection should be explicit when `LLM_PROVIDER` is set and otherwise follow a documented precedence:
  1. Azure when Azure settings are complete.
  2. OpenAI when `OPENAI_API_KEY` is set.
  3. Claude when `ANTHROPIC_API_KEY` is set.
  4. Ollama when it is reachable and configured, even if no hosted-provider key is available.
- If Ollama is the only fallback and is unavailable, raise a clear error naming the provider and its required settings instead of silently continuing.
- For the phrase "if OpenAI API key or Claude API key is not available," implement Ollama fallback when no usable hosted provider key/provider is selected. Do not silently mix credentials from providers.

## 3. Unified LLM client

- Use Python standard-library HTTP support rather than third-party SDK packages.
- Expose a provider-neutral interface such as `complete_structured(system_prompt, user_prompt, schema)`.
- Provider adapters:
  - OpenAI Responses API.
  - Azure OpenAI Chat Completions API.
  - Claude Messages API.
  - Ollama `/api/chat` or `/api/generate`.
- Authentication headers:
  - OpenAI: `Authorization: Bearer <key>`.
  - Azure OpenAI: `api-key: <key>`.
  - Claude: `x-api-key: <key>` and `anthropic-version`.
  - Ollama: no API key header unless an optional local/reverse-proxy setup requires one.
- Request structured JSON/JSON-schema output through provider-supported response-format fields when available.
- Provider adapters that cannot enforce JSON Schema natively must request strict JSON and validate locally against the project's JSON Schema before returning.
- Parse and validate the result locally. Raise a clear error for malformed or schema-invalid output.
- Raise a clear error if no LLM client/provider is configured or Ollama cannot be reached.
- Keep HTTP URL construction and provider-specific payload/header behavior isolated in each adapter.

## 4. Intent classification

- Send the user's question to the selected provider and classify it as exactly `claims`, `underwriting`, or `policy`, plus a short reason.
- Validate the enum and reason locally rather than accepting arbitrary model output.
- Use the result to select downstream tools/evidence:
  - Claims → claim document checker, then deductible calculator.
  - Underwriting → underwriting referral checker.
  - Policy → matching policy and general evidence records only.

## 5. Document processing

- Accept an optional document path and document type.
- Support `.txt` and `.json` using built-in file and JSON libraries.
- Detect unsupported/missing files and document format mismatches with clear errors.
- Normalize JSON and text into a predictable structure for the rest of the pipeline.
- Skip document processing/tool execution when no relevant document is attached.

## 6. Tools and evidence

### Claim document checker

- Validate required claim fields.
- Return missing fields and checks performed.
- Stop claims tool execution when required fields are missing.

### Deductible calculator

- Run only after the claim document checker succeeds.
- Calculate from clearly defined document/policy inputs and include formula/input details.

### Underwriting referral checker

- Evaluate referral rules from the underwriting JSON.
- Return referral status/evidence and customer-facing considerations.

### Policy evidence

- Filter records by matching policy/query identifiers.
- Include only matching policy and general evidence records.
- Exclude unrelated records.

## 7. Risk flags and final response

- Underwriting: include a flag requiring customer-facing language and avoid presenting uncertain referrals as final decisions.
- Claims: include a no-final-decision flag and direct the customer to a licensed claims handler.
- Final output should contain intent, evidence used, risk flags, tool results, final answer, and ordered trace.

## 8. End-to-end trace

Execute stages in a fixed order:

1. Configuration/client check.
2. Intent classification.
3. Document load/parse.
4. Evidence retrieval.
5. Tool execution.
6. Risk flagging.
7. Response generation.

Record stage name, status/outcome, whether the LLM was used, and relevant identifiers. Preserve trace entry order.

## 9. Testing

- Fake LLM client with deterministic structured responses.
- Unit tests for claims, underwriting, policy filtering, missing claims fields, missing provider, invalid timeout, malformed/schema-invalid LLM output, Ollama fallback selection, and trace ordering.
- Live integration tests gated by explicit opt-in and available credentials:
  - `RUN_LIVE_LLM_TEST=1`
  - optionally `LIVE_LLM_PROVIDER=openai|azure|claude|ollama`
- Tests must pass without third-party packages or real credentials.
- Ollama tests should be skipped unless a test flag and reachable local service are configured.

## 10. Sample files

The `examples/` directory will include:

- `documents/claims/claim_form.txt`
- `documents/claims/claim_form_missing_fields.txt`
- `underwriting_application.json`
- `policy_records.json`
- `queries.json`
- `.env.example` at repository root

Example documents should cover:

- A complete claim that exercises both claim checking and deductible calculation.
- A claims form with missing fields to verify tool skipping.
- An underwriting application that exercises referral rules.
- Policy records with matching and unrelated entries.

## 11. Delivery

- README with setup, `.env`, usage, Ollama setup, and tests.
- Screenshots of representative workflow/output.
- Report covering objective, implementation, sample outcomes, limitations, and future enhancements.
- Submission package containing source, tests, `.env.example`, report, README, and screenshots.

Recommended sequence: configuration and fakeable provider interface → structured schemas/intent validation → document loading/tools → evidence/risk handling → orchestrator → tests → Ollama/Claude adapters → README/report/screenshots.
