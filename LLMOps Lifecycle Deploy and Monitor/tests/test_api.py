from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.model import Generation
from app.monitoring import GenerationMetrics


class FakeGenerator:
    def generate(
        self,
        message: str,
        *,
        max_new_tokens: int,
        temperature: float,
        top_p: float,
    ) -> Generation:
        return Generation(
            text="That sounds difficult. Take things one step at a time.",
            input_tokens=12,
            output_tokens=11,
        )


class FakeTracker:
    def __init__(self) -> None:
        self.generations: list[GenerationMetrics] = []
        self.ratings: list[int] = []

    def start(self) -> None:
        pass

    def log_generation(self, metrics: GenerationMetrics) -> None:
        self.generations.append(metrics)

    def log_feedback(self, rating: int) -> None:
        self.ratings.append(rating)

    def close(self) -> None:
        pass


def make_client() -> tuple[TestClient, FakeTracker]:
    tracker = FakeTracker()
    application = create_app(
        generator=FakeGenerator(),
        tracker=tracker,
        settings=Settings(),
    )
    return TestClient(application), tracker


def test_chat_returns_response_safety_notice_and_token_metrics() -> None:
    client, tracker = make_client()

    with client:
        response = client.post("/v1/chat", json={"message": "I feel overwhelmed."})

    assert response.status_code == 200
    body = response.json()
    assert body["response"].startswith("That sounds difficult.")
    assert body["input_tokens"] == 12
    assert body["output_tokens"] == 11
    assert body["latency_ms"] >= 0
    assert "not a substitute" in body["safety_notice"]
    assert len(tracker.generations) == 1
    assert tracker.generations[0].input_tokens == 12


def test_chat_rejects_invalid_generation_parameters() -> None:
    client, _ = make_client()

    with client:
        response = client.post(
            "/v1/chat", json={"message": "Hello", "max_new_tokens": 1000}
        )

    assert response.status_code == 422


def test_chat_rejects_blank_message() -> None:
    client, _ = make_client()

    with client:
        response = client.post("/v1/chat", json={"message": "   "})

    assert response.status_code == 422


def test_chat_rejects_prompts_over_model_token_limit() -> None:
    class OversizedGenerator(FakeGenerator):
        def generate(
            self,
            message: str,
            *,
            max_new_tokens: int,
            temperature: float,
            top_p: float,
        ) -> Generation:
            from app.model import InputTooLongError

            raise InputTooLongError("Input exceeds the model token limit.")

    client = TestClient(create_app(generator=OversizedGenerator(), tracker=FakeTracker()))

    with client:
        response = client.post("/v1/chat", json={"message": "A" * 100})

    assert response.status_code == 422
    assert response.json()["detail"] == "Input exceeds the model token limit."


def test_feedback_logs_only_rating_for_valid_request_id() -> None:
    client, tracker = make_client()

    with client:
        response = client.post(
            "/v1/feedback",
            json={"request_id": "d85f5b5e-f546-4bfc-8667-412a953cdd32", "rating": 5},
        )

    assert response.status_code == 200
    assert response.json() == {"status": "recorded"}
    assert tracker.ratings == [5]


def test_feedback_rejects_non_uuid_request_id() -> None:
    client, _ = make_client()

    with client:
        response = client.post(
            "/v1/feedback", json={"request_id": "not-a-uuid", "rating": 3}
        )

    assert response.status_code == 422


def test_health_endpoint() -> None:
    client, _ = make_client()

    with client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
