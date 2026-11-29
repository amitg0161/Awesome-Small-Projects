# Agentic RAG: Router-Retriever System

A CrewAI workflow that routes a natural-language question to a PDF search tool,
Tavily web search, or a direct-answer path. A separate retriever agent answers
from the selected source, and the app records a compact interaction trace.

## Requirements and setup

- Python 3.10+
- Ollama for local inference when no OpenAI key is configured
- A PDF to search, stored at `knowledge/source.pdf` by default
- A Tavily API key only for questions routed to web search

From this directory in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
New-Item -ItemType Directory -Force knowledge
```

Copy a PDF you are authorized to use into `knowledge/source.pdf`. The path can
also be changed with `RAG_PDF_PATH` in `.env`.

### Ollama fallback

`LLM_PROVIDER=auto` uses OpenAI when `OPENAI_API_KEY` is set and otherwise
selects Ollama, so no hosted LLM API key is needed for routing, generation, or
PDF embeddings. Install/start Ollama and pull both local models:

```powershell
ollama pull llama3.2
ollama pull nomic-embed-text
ollama serve
```

Set `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, or `OLLAMA_EMBEDDING_MODEL` in `.env`
when using different Ollama settings. `LLM_PROVIDER=ollama` always selects
Ollama. An explicit `LLM_PROVIDER=openai` without `OPENAI_API_KEY` also falls
back to Ollama and emits a notice.

`TAVILY_API_KEY` is separate from the language-model key and is needed only for
the web-search route. Without it, PDF and direct-answer queries still work;
attempting a web search fails with a clear configuration error.

## Run the notebook

Open `agentic_rag_router_retriever.ipynb` in Jupyter and run the cells in order.
The notebook demonstrates a PDF query and a current-information query. The web
example is skipped when `TAVILY_API_KEY` is not configured.

The same workflow can be run from Python:

```python
from agentic_rag import AgenticRAG

result = AgenticRAG().run("What does the attached PDF say about eligibility?")
print(result.route)
print(result.answer)
print(result.trace)
```

## Architecture and trade-offs

1. The Router Agent classifies the query as `pdf`, `web`, or `direct`.
2. The Retriever Agent receives only the selected retrieval tool and returns a
   concise answer. PDF answers are grounded in retrieved passages; web answers
   cite result URLs; direct answers are reserved for general, non-current
   questions.
3. Each run appends the query, selected route, and task outputs to
   `logs/interactions.jsonl`.

The log is local and excluded from version control. It records routing and
agent outputs for traceability, not private chain-of-thought. Treat question
and answer logs as potentially sensitive and remove them when no longer needed.

Ollama avoids hosted LLM and embedding credentials but requires the local
service and models. Tavily is still an external search service, so current web
search requires its API key. The router and retrieval responses are generated
by an LLM; validate results against the cited source before relying on them.

## Tests

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

The tests cover provider selection, the no-OpenAI-key Ollama fallback, route
validation, and embedding-provider configuration. They do not call Ollama,
OpenAI, or Tavily.
