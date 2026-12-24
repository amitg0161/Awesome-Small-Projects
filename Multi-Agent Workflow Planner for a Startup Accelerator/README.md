# Startup Accelerator Multi-Agent Workflow

A runnable Python demo that turns a startup domain into a ten-slide pitch deck outline. The workflow is orchestrated with **LangGraph**, and writes a local JSON Lines trace of agent handoffs and peer feedback.

## Environment files

These files are in the project root (`module-9`):

| File/folder | Purpose |
| --- | --- |
| `requirements.txt` | Python dependency list (`langgraph`, `ipykernel`, `python-dotenv`). |
| `.env.example` | Safe configuration template to copy to `.env`; contains no credentials. |
| `.env` | Local provider settings. The OpenAI key is blank in this setup. Keep this local and exclude it from the submission ZIP. |
| `.venv/` | Created by the setup steps below. It is not included in the submission ZIP; installed packages can be recreated from `requirements.txt`. |

## Setup on Windows

The submission folder intentionally does not include a virtual environment. From the project directory, create one and install the dependencies:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m ipykernel install --user --name accelerator-agents --display-name "Python (Accelerator Agents)"
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

For local model inference, install Ollama, then run `ollama pull qwen:latest`. Ollama's desktop app usually starts the local service; if it is not running, start it with `ollama serve`. The included `.env.example` selects Ollama and leaves `OPENAI_API_KEY` blank, so no cloud key is needed. To use a cloud provider instead, add its key to your private `.env` file. With no provider configured, the workflow uses its deterministic built-in profiles.

## Run

From this directory, run:

```text
python -m accelerator_agents.cli healthtech
python -m accelerator_agents.cli climate --region "United States" --trace-file logs/climate.jsonl
python -m accelerator_agents.cli fintech --json
```

The CLI prints the pitch outline and a human-readable interaction trace. The structured log is appended to `workflow_trace.jsonl` by default; `--trace-file` changes its location. `--json` prints the complete workflow state, including agent outputs and trace events.

Run the focused tests with:

```text
python -m unittest discover -s tests -v
```

## Jupyter notebook and model providers

Open [startup_accelerator_workflow.ipynb](./startup_accelerator_workflow.ipynb) in Jupyter or VS Code and run its cells from top to bottom. Select the `Python (Accelerator Agents)` kernel registered in the setup steps. Edit the domain and region variables in the notebook before running the workflow.

Automatic provider selection prefers `OPENAI_API_KEY`, then `ANTHROPIC_API_KEY` (or `CLAUDE_API_KEY`), then a reachable local Ollama server, then Hugging Face when an `HF_TOKEN` (or `HUGGINGFACEHUB_API_TOKEN`) is set. If none are available, the deterministic workflow still runs. Set `ACCELERATOR_LLM_PROVIDER` to `openai`, `anthropic`, `ollama`, `huggingface`, or `none` to select explicitly. Never put API keys directly in the notebook.

For local Ollama, install Ollama, start its service, and pull the notebook's default model with `ollama pull qwen:latest`. If using another installed model, set `OLLAMA_MODEL` in `.env` and the notebook. Configure `OLLAMA_HOST` if needed. Hugging Face uses the Inference Providers chat-completions endpoint; configure `HF_MODEL` for a model enabled for your account. Optional model overrides are `OPENAI_MODEL` and `ANTHROPIC_MODEL`. The Research Agent's LLM output is explicitly treated as hypotheses; numeric claims are discarded and the remaining content still needs validation. Funding suggestions remain curated and should be checked against official program pages.

## Preparing the submission ZIP

Include `README.md`, `requirements.txt`, `.env.example`, the `accelerator_agents/` source, `tests/` (including the saved pitch outputs), and `startup_accelerator_workflow.ipynb`. Do not include `.venv/`, your private `.env`, `workflow_trace.jsonl`, or `__pycache__/`; the recipient can recreate the Python environment by following the setup steps above.

## Architecture and agent responsibilities

`AcceleratorWorkflow` builds a LangGraph `StateGraph`. Each node consumes shared state and returns its contribution; the explicit edges make context handoffs and the feedback cycle inspectable.

1. **Research Agent** maps the domain to a small built-in profile and returns customer problems, directional market signals, risks, and validation questions. Its result is indexed in local vector memory.
2. **Funding Advisor** retrieves the research handoff, then uses it and the founder region to suggest candidate funding routes. For the United States, it includes relevant federal programs and their official program pages. For other regions, it provides a grant-discovery route rather than implying U.S. program eligibility.
3. **Pitch Coach** retrieves the Research and Funding handoffs from the vector memory and combines them into a ten-slide outline. It does not invent market-size figures, traction, team credentials, or a fundraising amount.
4. **Peer Review** checks whether the funding slide connects each candidate to a plausible fit and states eligibility checks. Its feedback routes back to the Pitch Coach for one refinement pass; a second review ends the graph.

### Agent state graph

```mermaid
flowchart TD
    START([START]) --> Research[Research Agent]
    Research --> Funding[Funding Advisor]
    Funding --> Pitch[Pitch Coach]
    Pitch --> Review[Peer Review]
    Review --> Route{Feedback present<br/>and revision less than 2?}
    Route -- Yes: refine --> Pitch
    Route -- No: finish --> END([END])
```

The diamond represents LangGraph's conditional route from Peer Review, not another agent. The reviewer sends actionable funding-slide feedback to the Pitch Coach for one refinement pass; otherwise the graph ends.

## Traceability, assumptions, and trade-offs

The JSONL trace records timestamps, session IDs, agent names, event types, handoff summaries, review notes, and concise input/output details, including vector-memory retrieval similarity. This narrates the workflow and its context transfers without logging private chain-of-thought. Memory uses deterministic, hashed token vectors and cosine similarity; it is local and scoped to one workflow run, not a persistent semantic embedding database.

Without an LLM provider, the demo uses deterministic domain profiles rather than live web research. When configured, the LLM adds market hypotheses and personalizes the pitch thesis but does not conduct sourced research or determine grant eligibility. Market signals are **discovery hypotheses**, not current sourced market findings; founders should validate them with customers and reliable sources before using them externally. Funding matches are leads, not eligibility determinations or funding guarantees. Program scope, deadlines, and rules change, so check the linked official sources. The trade-off is an immediately runnable, inspectable workflow that does not require API credentials, at the cost of less domain breadth and no real-time research.

The feedback loop is deliberately bounded to one refinement pass to keep the run predictable and prevent unbounded graph cycles.
