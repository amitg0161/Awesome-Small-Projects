import sys
from types import SimpleNamespace

from app.monitoring import GenerationMetrics, MetricsTracker


def test_tracker_logs_token_latency_and_feedback_without_message_content(monkeypatch) -> None:
    logged: list[dict[str, float | int]] = []
    finished: list[bool] = []
    fake_run = SimpleNamespace(
        log=lambda values: logged.append(values),
        finish=lambda: finished.append(True),
    )
    initialized: list[dict[str, str | None]] = []

    def fake_init(*, project: str, entity: str | None, job_type: str):
        initialized.append({"project": project, "entity": entity, "job_type": job_type})
        return fake_run

    monkeypatch.setitem(sys.modules, "wandb", SimpleNamespace(init=fake_init))
    tracker = MetricsTracker(enabled=True, project="test-project", entity="test-entity")
    tracker.start()
    tracker.log_generation(
        GenerationMetrics(latency_ms=123.45, input_tokens=42, output_tokens=17)
    )
    tracker.log_feedback(4)
    tracker.close()

    assert initialized == [
        {"project": "test-project", "entity": "test-entity", "job_type": "supportive-chat-api"}
    ]
    assert logged == [
        {
            "chat/latency_ms": 123.45,
            "chat/input_tokens": 42,
            "chat/output_tokens": 17,
            "chat/total_tokens": 59,
        },
        {"feedback/rating": 4, "feedback/count": 1},
    ]
    assert finished == [True]
