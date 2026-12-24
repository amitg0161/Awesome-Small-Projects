# PolicyPilot project report

## Introduction

I developed PolicyPilot as a smart insurance assistant that classifies insurance questions as claims, underwriting, or policy, processes optional text/JSON documents, retrieves relevant evidence, executes intent-specific tools, applies risk flags, and produces a traceable final result. I consider this relevant because it can reduce repetitive manual review work while making the evidence and execution path visible.

## Implementation overview

I implemented PolicyPilot with Python standard-library modules only. I load `.env` values without overwriting process environment variables and validate timeout/provider settings. I designed a provider-neutral `complete_structured` interface for OpenAI Responses, Azure OpenAI Chat Completions, Claude Messages, and Ollama. I parse responses and validate them locally against JSON-like schemas.

I built my orchestrator to run configuration/client checking, intent classification, document processing, evidence retrieval, tool execution, risk flagging, and response generation in a fixed order. I require complete claims fields before tool execution, use referral rules for underwriting, and filter policy requests to matching and general records.

I also provide [PolicyPilot_assistant.ipynb](PolicyPilot_assistant.ipynb) as an interactive Jupyter/VS Code entry point. The notebook locates the project, loads `.env` configuration when present, and checks Azure OpenAI settings before OpenAI. If neither hosted option is usable, it connects to Ollama, lists installed models through `/api/tags`, selects `OLLAMA_MODEL` when available or the first installed model otherwise, and runs the same assistant orchestrator. It includes configurable role, query, document path, policy number, and a 300-second LLM timeout. Claude notebook selection is not implemented, although Claude remains supported by the command-line application.

## Testing approach

I use a fake LLM client, deterministic sample documents, and the Python `unittest` library in my unit suite. I designed it to require no real API key and cover claims, underwriting, policy evidence, trace ordering, timeout/configuration validation, schema validation, and rejection of an unconfigured `PolicyPilot` client.

I include one live integration test for hosted providers. I skip it unless all of the following are present:

- `RUN_LIVE_LLM_TEST=1` for explicit opt-in.
- `LIVE_LLM_PROVIDER` set to `openai`, `azure`, or `claude`.
- The corresponding API key in the environment.
- Azure endpoint and deployment settings when Azure is selected.

I intend the live test to verify that a real provider can return a valid structured intent response. I configured it not to run automatically and not to run with Ollama; I cover Ollama as a local/fallback provider rather than an API-key live test. I expect the test suite to report this live test as skipped when credentials or explicit opt-in are absent.

## Sample results

I use a complete claim sample that runs claim checking and deductible calculation and includes a licensed-claims-handler risk flag. I use an incomplete claim sample that reports missing fields and skips deductible calculation. I use my underwriting application to identify referral reasons and customer-facing-language requirements. I expect my policy evidence run to include matching `POL-AUTO-204` and general records while excluding unrelated policies.

## Key insights

- I learned that provider-neutral interfaces can keep orchestration independent of hosted/local model APIs.
- I found that local schema validation makes fake and live clients easier to test consistently.
- I implemented missing-document/missing-field handling to prevent tools from running on insufficient evidence.
- I use ordered traces to improve reviewability of the assistant's decisions.

## Limitations

- I consider this implementation educational and not a substitute for licensed insurance judgment.
- I recognize that structured-output support differs across provider APIs and model versions.
- I note that Ollama availability and model quality depend on the local machine.
- I use the included policy and underwriting rules as examples, not production insurance rules.
- I should verify authentication and HTTP behavior against current provider endpoints.

## Future enhancements

- I plan to add provider-native JSON Schema response formats where supported.
- I plan to add persistent audit storage and redaction controls.
- I plan to add document OCR/PDF support and stronger document parsers.
- I plan to integrate tested policy/rule repositories and human approval workflows.
- I plan to add monitoring, retry/backoff policies, and provider health checks.
