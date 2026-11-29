# Supportive Chat LLMOps Prototype

A small, non-clinical supportive-message prototype built with a Hugging Face
sequence-to-sequence model, FastAPI, optional Weights & Biases (W&B) metrics,
and a Gradio test interface. It is an educational example, not a medical
service or a crisis-response system.

## Architecture

```text
Mobile client / Gradio
        |
        | POST /v1/chat
        v
FastAPI -- thread-pool inference --> google/flan-t5-small
   |
   +-- request latency and model-token counts --> W&B (optional)
   +-- structured rating feedback -----------> W&B (optional)
```

The model and its tokenizer load once when the API starts. The API validates
generation parameters, rejects prompts exceeding the configured model-token
limit, and runs synchronous Transformers inference outside the async event loop.
There is no offline training dataset in this prototype: request data is ingested
directly through the validated chat API, tokenized in memory, and not persisted.
Only generated numeric metrics and optional 1–5 feedback are sent to W&B.
The response reports the tokenizer's full formatted-prompt token count
(including instructions and input special tokens) and generated content-token
count (excluding special tokens), plus generation latency including time
waiting for the single model instance but excluding W&B logging. `tiktoken` is
included in the requested dependencies but is not used for counting: counts
must come from the selected Hugging Face model's own tokenizer to be accurate.

### API

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness check |
| `POST` | `/v1/chat` | Generate a supportive message |
| `POST` | `/v1/feedback` | Record a 1–5 structured rating |

Example request:

```json
{
  "message": "I feel overwhelmed by everything I need to do.",
  "max_new_tokens": 80,
  "temperature": 0.7,
  "top_p": 0.9
}
```

The chat response contains a `request_id`, `response`, fixed `safety_notice`,
`input_tokens`, `output_tokens`, and `latency_ms`. Feedback accepts the response
UUID and a rating from 1 to 5; it intentionally has no free-text field.
Interactive API documentation is available at `/docs`.

## Local setup

Python 3.11 or newer is recommended. The first model load downloads weights
from Hugging Face and may take a few minutes; the small default model can run
on CPU. Gradio is pinned to 5.x because Gradio 6.x requires Hugging Face Hub
1.x, which conflicts with the Transformers 4.x version pinned here.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -c "import sys, tokenizers, transformers; print(sys.executable); print('tokenizers=' + tokenizers.__version__); print('transformers=' + transformers.__version__)"
```

Start the API:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000/docs` to try the endpoints.

If startup reports a `tokenizers` version mismatch, check that Python and
Uvicorn both come from `.venv` rather than a global installation:

```powershell
Get-Command python, uvicorn
.\.venv\Scripts\python.exe -m pip show tokenizers
```

The project pins `tokenizers==0.21.4` for `transformers==4.55.2`. Reinstall
with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, then use
the `.venv\Scripts\python.exe -m uvicorn ...` command above. Avoid upgrading
Transformers alone to work around this error.

### Optional Gradio UI

In another terminal with the environment activated:

```powershell
.\.venv\Scripts\python.exe -m app.ui
```

Open `http://localhost:7860`. Set `API_URL` in `.env` if the API is not at
`http://127.0.0.1:8000`. The UI can also submit a 1–5 rating for the generated
response; only the rating is sent as feedback.

## W&B monitoring

Tracking is off by default. To enable it, set `WANDB_ENABLED=true` and provide
`WANDB_API_KEY` through the process environment or `.env`; optionally set
`WANDB_ENTITY`. Never commit `.env` or share the API key. Start the API and
metrics are logged to the selected W&B project:

- `chat/latency_ms`
- `chat/input_tokens`
- `chat/output_tokens`
- `chat/total_tokens`
- `feedback/rating` and `feedback/count`

No prompt text, generated text, names, or free-text feedback are sent to W&B or
written to application logs. The dashboard is created in the configured W&B
workspace; this project does not include fabricated screenshots or a shared
dashboard URL. The live validation run below contains the logged metrics:

- [W&B validation run](https://wandb.ai/amitg0161-simplilearn/supportive-chatbot/runs/y4miv6do)

It records per-request latency and input/output/total tokens, along with a
structured rating. Use the run's charts to review the metrics; only synthetic
test input was sent.

## Docker

Docker uses a CPU-only PyTorch wheel, runs as a non-root user, and downloads the
model on first startup. From this directory:

```powershell
docker build -t supportive-chat .
docker run --rm --name supportive-chat -p 8000:8000 --env-file .env supportive-chat
```

Then open `http://localhost:8000/docs`. To persist the Hugging Face model cache,
add `-v hf-cache:/home/app/.cache/huggingface` to `docker run`.

The optional UI runs as a separate process. On a user-defined Docker network,
set `API_URL=http://supportive-chat:8000` for the UI container (or point it at
the host API); publish port 7860 to open the UI.

## Load simulation

Start the API, then use a synthetic, non-sensitive message to measure concurrent
request behavior:

```powershell
python scripts/load_test.py --requests 20 --concurrency 4
python scripts/load_test.py --requests 40 --concurrency 8 --url http://127.0.0.1:8000
```

The script reports client and API-generation median/p95 latency, throughput, and
failures. Results depend on CPU/GPU, model download/cache state, and
concurrency; record actual results from the target environment rather than
assuming a benchmark. Generation is serialized per model instance for
predictable memory use; high concurrency can increase queueing latency.

### Validation results

Validated locally on 2026-11-29 with the CPU-only Docker image and synthetic
messages:

| Check | Result |
| --- | --- |
| Docker image build | Passed; `supportive-chat:latest` built (2.25 GB) |
| Container API | `/health` returned `ok`; Swagger `/docs` returned HTTP 200 |
| Live model | `google/flan-t5-small` generated a non-empty response; the response included model-token counts and latency |
| Feedback | `/v1/feedback` accepted a 1–5 rating |
| Gradio UI | Container served the UI and exposed both generation and feedback actions |
| W&B | Credentials authenticated; completed run contains 8 history rows (7 synthetic generations and 1 rating) with all six expected metric fields |
| Automated checks | 10 tests passed; Ruff passed; clean Docker image reported no broken requirements |

The W&B run summary's final generation recorded 88 input tokens, 17 output
tokens, 105 total tokens, and 429.95 ms generation latency. This is one
synthetic request's measurement, not a general performance guarantee.

Two short load-test runs against the warm, CPU-only container produced:

| Requests / concurrency | Throughput | Client median / p95 | API generation median / p95 |
| --- | ---: | ---: | ---: |
| 2 / 1 | 4.29 requests/s | 232.36 / 302.32 ms | 201.75 / 255.07 ms |
| 4 / 2 | 4.89 requests/s | 405.81 / 447.08 ms | 378.91 / 430.91 ms |

The second run shows increased latency under concurrent requests. These small
measurements are for demonstration only; they are not capacity targets.

## Requirement checklist and reflection

- **Data ingestion/model initialization:** request payloads are validated and
  tokenized in memory; the pretrained model/tokenizer load at API startup. No
  separate dataset or training job was supplied or created.
- **FastAPI and mobile integration:** versioned chat and feedback endpoints,
  JSON validation, request IDs, health check, and `/docs`.
- **Monitoring:** actual W&B run above tracks latency, tokenizer-derived token
  counts, and numeric user feedback without transmitting conversation text.
- **UI:** optional Gradio input, generation controls, response display, and
  rating control.
- **Containerization/deployment:** image built and run locally on port 8000;
  Swagger was reachable from the host.
- **Scaling simulation:** included load-test script and two executed traffic
  levels. Gunicorn/worker memory trade-offs and production scaling options are
  discussed above.
- **Ethics and privacy:** non-clinical scope, safety notice, no conversation
  persistence, no text feedback, and recommendations for access control,
  retention, clinical review, and emergency-resource planning are documented.

The dependency validation caught an incompatibility between Gradio 6.x and the
pinned Transformers 4.x Hugging Face Hub requirements; Gradio is now pinned to
compatible 5.49.1. The next steps for a real deployment are authentication and
rate limiting, clinical/privacy review, monitored GPU or dedicated inference
serving, and CI/CD with deployment-specific load and safety evaluations.

## Scaling and operational safeguards

- Start with one model-serving process per available accelerator. Each Uvicorn
  or Gunicorn worker loads its own model copy and can multiply memory use; do
  not increase workers without measuring memory and throughput. Benchmark
  worker counts with the included synthetic load script.
- For higher throughput, consider a dedicated inference server, batching,
  GPU-backed instances, request limits/timeouts, authenticated clients, and
  horizontal replicas behind a load balancer. Add autoscaling only after
  observing queue depth, latency percentiles, errors, and accelerator use.
- Protect endpoints with authentication and rate limits before exposing them
  publicly. Use TLS, restrict access to dashboards, define retention, and avoid
  collecting identifying or clinical details. This example does not persist
  conversations, implement authentication, or detect emergencies.
- The model may be inaccurate or unsuitable. Do not use it to diagnose, triage,
  or replace licensed care. Review generated content, establish clinical and
  privacy governance, test with domain experts, provide region-appropriate
  crisis resources, and obtain ethics/legal review before any real-world use.

## Validation

Install development dependencies and run the tests:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The tests use a fake generator and a mocked W&B run; they do not download model
weights, contact W&B, or require W&B credentials. For the live Docker/model/W&B
smoke test, use only a synthetic message; its results and dashboard link are
recorded in the validation section.
