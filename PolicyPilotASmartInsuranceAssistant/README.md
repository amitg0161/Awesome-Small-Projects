# PolicyPilot: A Smart Insurance Assistant

I built PolicyPilot as an intent-driven insurance assistant using Python standard-library modules. I included support for OpenAI, Azure OpenAI, Claude, and an Ollama fallback.

## Prerequisites

- Python 3.10 or later.
- Windows PowerShell (commands below), VS Code, or another terminal.
- A provider API credential for my hosted OpenAI/Azure/Claude use, or Ollama running locally.

I implemented PolicyPilot with Python standard-library modules, so I require no third-party `pip` packages.

## Setup and dependency installation

1. Open a terminal in the project directory.
2. Create and activate a virtual environment:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
```

If `py -3.10` is unavailable, I use `py -m venv .venv` or `python -m venv .venv`.

3. I have no third-party packages to install. I include [requirements.txt](requirements.txt) to document that dependency state for submission tooling. I can confirm standard-library unittest execution with:

```powershell
python -m unittest discover -s tests -v
```

If my submission process requires an explicit pip install step, I use:

```powershell
python -m pip install -r requirements.txt
```

4. Copy `.env.example` to `.env`:

```powershell
Copy-Item .env.example .env
```

5. I configure one hosted provider in `.env`, or I start Ollama and set `LLM_PROVIDER=ollama`.

## Application usage

I run the assistant from the project directory:

```powershell
python main.py "Please check this claim document and calculate the deductible." --role claims_handler --document documents/claims/claim_form.txt
```

I add `--json` to print the complete structured result.

Other examples:

```powershell
# Underwriting
python main.py "Should this application be referred for review?" --role underwriter --document examples/underwriting_application.json

# Policy evidence
python main.py "What does policy POL-AUTO-204 cover?" --role policy_staff --policy-number POL-AUTO-204

# Incomplete claims document; tools should be skipped
python main.py "Check this claim." --role claims_handler --document documents/claims/claim_form_missing_fields.txt
```

I return the classified intent, answer, evidence, risk flags, tool results, and ordered trace. I expect LLM calls to produce JSON and validate them locally.

## Notebook usage

I include [PolicyPilot_assistant.ipynb](PolicyPilot_assistant.ipynb) for running PolicyPilot interactively in Jupyter or VS Code.

1. Open the notebook in a Python environment with Jupyter/IPython support.
2. Run the project setup cell so it locates the project directory and imports PolicyPilot.
3. Run the provider configuration cell. It checks the project `.env` file first; if Azure OpenAI settings are complete, it selects Azure OpenAI, and otherwise it selects OpenAI when `OPENAI_API_KEY` is configured.
4. If neither hosted configuration is available, it switches to Ollama, queries `/api/tags`, prints the installed models, and selects `OLLAMA_MODEL` when that model is installed or the first available model otherwise.
5. Set `role`, `query`, `document_path`, and optional `policy_number` in the run configuration cell, then run the final cell to print the answer and structured result.

The notebook uses a 300-second LLM timeout. Ollama must be running and have at least one installed model. Hosted notebook-provider selection supports Azure OpenAI and OpenAI; Claude remains available through the command-line application and project provider configuration.

## Providers

I set `LLM_PROVIDER` explicitly or I use my provider-selection logic to choose an available provider:

1. Azure OpenAI when Azure settings are complete.
2. OpenAI when `OPENAI_API_KEY` is set.
3. Claude when `ANTHROPIC_API_KEY` is set.
4. Ollama when no hosted key/provider is usable.

### OpenAI

I set `OPENAI_API_KEY`, `OPENAI_MODEL`, and optionally `OPENAI_BASE_URL`.

### Azure OpenAI

I set `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_DEPLOYMENT`, and optionally `AZURE_OPENAI_API_VERSION`.

### Claude

I set `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, and optionally `ANTHROPIC_BASE_URL` and `ANTHROPIC_API_VERSION`.

### Ollama

I install and start Ollama, then pull a model:

```powershell
ollama pull llama3.1
```

I set `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_MODEL=llama3.1`, and `LLM_PROVIDER=ollama`. I configured the application to check `/api/tags` and raise a clear error if Ollama is unavailable.

## Structured output

I parse intent and final-answer responses as JSON and validate them locally against my project schemas. My OpenAI and Azure payloads request JSON Schema response formats, Claude receives the schema in its system instructions, and Ollama receives the schema as its format value. I validate every response locally before using it.

I check claims documents for required fields before tools run. When required fields are missing, I configured the application to skip both claim tools and record the missing fields and skip reason in the trace result.

## Tests

I run all tests with:

```powershell
python -m unittest discover -s tests -v
```

My unit tests use fake LLM responses and require no API key or network access.

For an explicitly enabled hosted-provider live test:

```powershell
$env:RUN_LIVE_LLM_TEST="1"
$env:LIVE_LLM_PROVIDER="openai"
$env:LLM_PROVIDER="openai"
$env:OPENAI_API_KEY="<real key>"
python -m unittest discover -s tests -v
```

I skip the live test unless `RUN_LIVE_LLM_TEST=1` and `LIVE_LLM_PROVIDER` is `openai`, `azure`, or `claude` with the corresponding real API key present. Azure additionally requires endpoint and deployment settings. I intentionally do not accept Ollama as the hosted live-test provider.

## Sample runs

- Claims: `documents/claims/claim_form.txt`
- Underwriting: `underwriting_application.json`
- Policy: use `--policy-number POL-AUTO-204`
- Missing-information claims: `documents/claims/claim_form_missing_fields.txt`

## Screenshots

I include representative submission screenshots in [screenshots/](screenshots/). I use them to document the workflow and generated-output/test evidence, and [workflow.html](screenshots/workflow.html) is my reproducible visual source.

- [End-to-end workflow](/C:/Projects/GitHub/capstone/one/screenshots/01-workflow-overview.png)
- [Claims generated output](/C:/Projects/GitHub/capstone/one/screenshots/02-claims-output.png)
- [Tests and trace](/C:/Projects/GitHub/capstone/one/screenshots/03-tests-and-trace.png)
- [Underwriting and missing-information safeguards](/C:/Projects/GitHub/capstone/one/screenshots/04-underwriting-safeguards.png)
- [Combined workflow evidence](/C:/Projects/GitHub/capstone/one/screenshots/01-workflow.png)

I created these presentation captures from my implemented fake-LLM/test paths and representative output. If the submission requires photos of live hosted-provider/API execution, I replace or supplement them with captures produced using an explicitly enabled live provider.

## Limitations

I view this as an educational standard-library implementation. Provider JSON-schema support varies, HTTP adapters require provider-specific API compatibility, Ollama availability is local environment-dependent, and I consider tool calculations to require validation against production policy rules before real use. I do not present it as a replacement for licensed insurance or claims decisions.
