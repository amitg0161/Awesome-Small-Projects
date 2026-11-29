# Supportive Chatbot LLMOps Project Report

**Validation date:** 2026-11-29  
**Project status:** Prototype requirements implemented and exercised locally  
**Primary evidence:** [Completed W&B run](https://wandb.ai/amitg0161-simplilearn/supportive-chatbot/runs/y4miv6do)

> This is an educational, non-clinical prototype. It is not a therapist, crisis
> service, diagnostic tool, or substitute for professional care.

## Executive summary

This project serves a pretrained Hugging Face model behind a FastAPI REST API,
records privacy-limited request and feedback metrics in Weights & Biases (W&B),
provides an optional Gradio interface, and packages the service in Docker. The
API and UI containers were started locally and exercised with synthetic input.
An authenticated W&B run contains seven generated responses and one feedback
rating. The test suite, dependency check in the Docker image, and Ruff checks
passed.

## Architecture and data flow

```text
Mobile / API client                 Optional Gradio UI
        |                                  |
        +---------- POST /v1/chat ---------+
                           |
                           v
                  FastAPI request validation
                           |
                thread-pool model generation
                           |
                           v
             Hugging Face Transformers model
                           |
             response + model-token counts
                           |
                 latency and counts to W&B

Gradio 1–5 feedback --> POST /v1/feedback --> W&B numeric rating
```

There is no offline training dataset in this prototype. User data is ingested
through the validated API request, tokenized in memory, and not persisted by
the application. The pretrained `google/flan-t5-small` tokenizer and model load
at API startup; the first startup downloads the model from Hugging Face. The
model is CPU-capable, and the validated Docker image uses CPU-only PyTorch.

### API contract

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness response |
| `POST` | `/v1/chat` | Generate a supportive message |
| `POST` | `/v1/feedback` | Record a numeric 1–5 rating |
| `GET` | `/docs` | Interactive Swagger UI |

`POST /v1/chat` accepts a nonblank `message`, `max_new_tokens`, `temperature`,
and `top_p`. It returns a request UUID, generated response, a fixed safety
notice, input/output token counts, and generation latency. The input count is
from the Hugging Face tokenizer applied to the full formatted prompt, including
system instructions and special tokens. The output count is generated content
tokens excluding special tokens. `tiktoken` is installed as requested but is
not used for counting because it would not match this model's tokenizer.

`POST /v1/feedback` accepts the response UUID and rating only; it has no
free-text field.

## Monitoring and feedback

W&B tracking is enabled by local environment configuration. The key stays in
the ignored `.env` file and is not included in this report or in the Docker
image. Logs contain numeric metrics and a request UUID; prompt and response
text are not logged or sent to W&B.

The completed [W&B run and charts](https://wandb.ai/amitg0161-simplilearn/supportive-chatbot/runs/y4miv6do)
contain eight history rows: seven synthetic chat generations and one rating.
Logged fields:

- `chat/latency_ms`
- `chat/input_tokens`
- `chat/output_tokens`
- `chat/total_tokens`
- `feedback/rating`
- `feedback/count`

The W&B run summary's final generation had 88 input tokens, 17 output tokens,
105 total tokens, and 429.95 ms latency. This is a single synthetic request,
not a performance guarantee.

### Monitoring evidence files

- [Monitoring metrics visualization](screenshots/monitoring_dashboard.png)
- [Load-test performance visualization](screenshots/load_test_performance.png)
- [Numeric W&B history export](data/wandb_metrics.csv)
- [Load-test results data](data/load_test_results.csv)

The PNGs are generated visualizations of the verified W&B history and load-test
results, **not screenshots of the W&B browser interface**. The official live W&B
run link above is provided for viewing the actual charts. If a browser
screenshot is required for LMS submission, sign in to W&B, open the run, and
capture its charts.

## Performance and scalability

Two short traffic simulations were run against the warm, CPU-only Docker
container using synthetic text. The load script reports both client-observed
and API generation latency. The latter includes time waiting for the
single-instance generation lock.

| Requests / concurrency | Throughput | Client median / p95 | API generation median / p95 |
| --- | ---: | ---: | ---: |
| 2 / 1 | 4.29 requests/s | 232.36 / 302.32 ms | 201.75 / 255.07 ms |
| 4 / 2 | 4.89 requests/s | 405.81 / 447.08 ms | 378.91 / 430.91 ms |

The concurrent run had higher latency, consistent with requests queueing behind
one model instance. These small measurements are demonstration results only;
they are not a capacity benchmark.

### Scaling recommendations

- Start with one model worker per available accelerator. Each Uvicorn or
  Gunicorn worker loads a separate model copy and can multiply memory use.
- For higher throughput, benchmark GPU-backed instances, batching, a dedicated
  inference server, and horizontal replicas behind a load balancer.
- Add authentication, rate limiting, timeouts, health/readiness monitoring,
  and autoscaling based on observed queue depth, latency percentiles, errors,
  and accelerator utilization.
- Run the supplied load script at gradually increasing traffic levels in the
  target deployment and preserve the output as a baseline before scaling.

## Container, UI, and local setup

The Docker image was built as `supportive-chat:latest` (2.25 GB), started on
host port 8000, and tested. `/health` returned `ok`; `/docs` returned HTTP 200.
The model generated a non-empty response with model-token counts, and feedback
was accepted. The optional Gradio container served its UI and exposed both the
generation and feedback actions on port 7860.

Windows setup:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Start the optional UI in a second terminal:

```powershell
.\.venv\Scripts\python.exe -m app.ui
```

Docker build and run:

```powershell
docker build -t supportive-chat .
docker run --rm --name supportive-chat -p 8000:8000 --env-file .env supportive-chat
```

Open `http://localhost:8000/docs`; the UI is at `http://localhost:7860`.
`API_URL` controls the UI's API target. The Docker model cache can be persisted
with a named volume mounted at `/home/app/.cache/huggingface`.

## Test evidence and validation

Validation completed against the project on 2026-11-29:

| Validation | Result |
| --- | --- |
| Unit/API/monitoring/load percentile tests | 10 passed |
| Ruff source checks | Passed |
| Python compilation | Passed |
| Docker image build | Passed |
| Clean Docker image dependency check | `No broken requirements found` |
| API, Swagger, and model generation | Passed |
| Gradio UI and registered actions | Passed |
| W&B authentication and upload | Passed; run finished with all expected metric fields |
| Synthetic load tests | Both scenarios completed; zero failed requests |

Run the automated checks locally with:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

The automated checks are in [API tests](../tests/test_api.py),
[W&B metric tests](../tests/test_monitoring.py), and
[load-test percentile tests](../tests/test_load_test.py). The synthetic
concurrency driver is [load_test.py](../scripts/load_test.py).

The unit tests use a fake generator and mocked W&B client; they do not require
credentials or download model weights. Live test evidence used synthetic
messages only.

## Ethics, privacy, and known limitations

- This model can produce inappropriate or inaccurate responses. It must not be
  used to diagnose, triage, or replace licensed care.
- Responses include a non-clinical safety notice and generation instructions
  against diagnosis and medical advice, but this prototype does not implement
  dependable crisis detection or region-specific crisis-resource routing.
- Conversations are not persisted by this service, and user text is excluded
  from logs and W&B. Numeric feedback and usage metrics are still data and
  require access control, retention, and dashboard governance.
- The prototype has no authentication, authorization, rate limiting, or
  formal clinical/privacy approval. Do not expose it publicly or use it with
  real sensitive health information without those safeguards and review.

## Reflection and next steps

The main implementation issue found during clean dependency validation was a
version conflict: Gradio 6.x required a Hugging Face Hub range incompatible
with the pinned Transformers 4.x release. Pinning Gradio to 5.49.1 resolved
installation, and the clean Docker image passed `pip check`.

During a later Windows startup attempt, the bare `uvicorn` command resolved to
the global Python installation, where `tokenizers==0.23.2` conflicted with
`transformers==4.55.2`. The project's interpreter has the pinned
`tokenizers==0.21.4`; invoking Uvicorn as
`.venv\Scripts\python.exe -m uvicorn ...` selects that environment explicitly.
This project-interpreter/model-import check now passes.

The load tests also show why adding workers without measurement is risky:
generation is serialized per model instance, and additional workers duplicate
model memory. Before any real deployment, next steps are authentication and
rate-limiting, domain-expert safety evaluation, a clinical/privacy governance
review, deployment-specific load testing, and then CI/CD and monitored
inference infrastructure.
