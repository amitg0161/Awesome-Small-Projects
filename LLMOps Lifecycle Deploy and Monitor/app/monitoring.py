from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class GenerationMetrics:
    latency_ms: float
    input_tokens: int
    output_tokens: int


class MetricsTracker:
    def __init__(self, enabled: bool, project: str, entity: str | None) -> None:
        self.enabled = enabled
        self.project = project
        self.entity = entity
        self.run = None
        self._lock = Lock()

    def start(self) -> None:
        if not self.enabled:
            return
        import wandb

        self.run = wandb.init(
            project=self.project,
            entity=self.entity,
            job_type="supportive-chat-api",
        )

    def log_generation(self, metrics: GenerationMetrics) -> None:
        with self._lock:
            if self.run is not None:
                self.run.log(
                    {
                        "chat/latency_ms": metrics.latency_ms,
                        "chat/input_tokens": metrics.input_tokens,
                        "chat/output_tokens": metrics.output_tokens,
                        "chat/total_tokens": metrics.input_tokens + metrics.output_tokens,
                    }
                )

    def log_feedback(self, rating: int) -> None:
        with self._lock:
            if self.run is not None:
                self.run.log({"feedback/rating": rating, "feedback/count": 1})

    def close(self) -> None:
        with self._lock:
            if self.run is not None:
                self.run.finish()
                self.run = None
