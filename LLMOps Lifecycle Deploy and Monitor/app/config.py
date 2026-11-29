import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    model_id: str = "google/flan-t5-small"
    model_device: str = "auto"
    max_input_tokens: int = 512
    wandb_enabled: bool = False
    wandb_project: str = "supportive-chatbot"
    wandb_entity: str | None = None

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        enabled = os.getenv("WANDB_ENABLED", "false").strip().lower()
        if enabled not in {"true", "false"}:
            raise ValueError("WANDB_ENABLED must be 'true' or 'false'")

        try:
            max_input_tokens = int(os.getenv("MAX_INPUT_TOKENS", "512"))
        except ValueError as exc:
            raise ValueError("MAX_INPUT_TOKENS must be an integer") from exc
        if max_input_tokens < 32:
            raise ValueError("MAX_INPUT_TOKENS must be at least 32")

        device = os.getenv("MODEL_DEVICE", "auto").strip().lower()
        if device not in {"auto", "cpu", "cuda"}:
            raise ValueError("MODEL_DEVICE must be 'auto', 'cpu', or 'cuda'")

        entity = os.getenv("WANDB_ENTITY", "").strip() or None
        return cls(
            model_id=os.getenv("MODEL_ID", "google/flan-t5-small").strip(),
            model_device=device,
            max_input_tokens=max_input_tokens,
            wandb_enabled=enabled == "true",
            wandb_project=os.getenv("WANDB_PROJECT", "supportive-chatbot").strip(),
            wandb_entity=entity,
        )
