import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.model import Generation, Generator, InputTooLongError, SupportiveGenerator
from app.monitoring import GenerationMetrics, MetricsTracker

logger = logging.getLogger("supportive_chat")
SAFETY_NOTICE = (
    "This prototype is not a substitute for professional care. If you may be in immediate "
    "danger, contact your local emergency services or a crisis support service."
)


class ChatRequest(BaseModel):
    message: Annotated[str, Field(min_length=1, max_length=4000)]
    max_new_tokens: Annotated[int, Field(ge=1, le=160)] = 80
    temperature: Annotated[float, Field(ge=0, le=1.5)] = 0.7
    top_p: Annotated[float, Field(gt=0, le=1)] = 0.9

    @field_validator("message")
    @classmethod
    def message_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must contain non-whitespace characters")
        return value


class ChatResponse(BaseModel):
    request_id: str
    response: str
    safety_notice: str
    input_tokens: int
    output_tokens: int
    latency_ms: float


class FeedbackRequest(BaseModel):
    request_id: str
    rating: Annotated[int, Field(ge=1, le=5)]


class FeedbackResponse(BaseModel):
    status: str


def create_app(
    generator: Generator | None = None,
    tracker: MetricsTracker | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    config = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        application.state.generator = (
            generator
            if generator is not None
            else SupportiveGenerator(config.model_id, config.model_device, config.max_input_tokens)
        )
        application.state.tracker = (
            tracker
            if tracker is not None
            else MetricsTracker(config.wandb_enabled, config.wandb_project, config.wandb_entity)
        )
        application.state.tracker.start()
        try:
            yield
        finally:
            application.state.tracker.close()

    application = FastAPI(
        title="Supportive Chat API",
        description="A small, non-clinical supportive-message generation prototype.",
        version="1.0.0",
        lifespan=lifespan,
    )

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.post("/v1/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest) -> ChatResponse:
        request_id = str(uuid.uuid4())
        started = time.perf_counter()
        try:
            result: Generation = await run_in_threadpool(
                application.state.generator.generate,
                request.message,
                max_new_tokens=request.max_new_tokens,
                temperature=request.temperature,
                top_p=request.top_p,
            )
        except InputTooLongError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        latency_ms = (time.perf_counter() - started) * 1000
        metrics = GenerationMetrics(
            latency_ms=round(latency_ms, 2),
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
        )
        await run_in_threadpool(application.state.tracker.log_generation, metrics)
        logger.info(
            "generation_complete request_id=%s latency_ms=%.2f input_tokens=%d output_tokens=%d",
            request_id,
            metrics.latency_ms,
            metrics.input_tokens,
            metrics.output_tokens,
        )
        return ChatResponse(
            request_id=request_id,
            response=result.text,
            safety_notice=SAFETY_NOTICE,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            latency_ms=metrics.latency_ms,
        )

    @application.post("/v1/feedback", response_model=FeedbackResponse)
    async def feedback(request: FeedbackRequest) -> FeedbackResponse:
        try:
            uuid.UUID(request.request_id)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="request_id must be a UUID") from exc
        await run_in_threadpool(application.state.tracker.log_feedback, request.rating)
        return FeedbackResponse(status="recorded")

    return application


app = create_app()
