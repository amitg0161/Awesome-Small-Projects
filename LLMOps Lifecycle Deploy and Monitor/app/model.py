from dataclasses import dataclass
from threading import Lock
from typing import Protocol


class InputTooLongError(ValueError):
    pass


@dataclass(frozen=True)
class Generation:
    text: str
    input_tokens: int
    output_tokens: int


class Generator(Protocol):
    def generate(
        self,
        message: str,
        *,
        max_new_tokens: int,
        temperature: float,
        top_p: float,
    ) -> Generation: ...


class SupportiveGenerator:
    def __init__(self, model_id: str, device_name: str, max_input_tokens: int) -> None:
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        if device_name == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("MODEL_DEVICE=cuda was requested but CUDA is unavailable")
        self.device = (
            "cuda"
            if device_name == "cuda" or (device_name == "auto" and torch.cuda.is_available())
            else "cpu"
        )
        self.max_input_tokens = max_input_tokens
        self._generation_lock = Lock()
        self.tokenizer = AutoTokenizer.from_pretrained(model_id)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(model_id).to(self.device)
        self.model.eval()

    def generate(
        self,
        message: str,
        *,
        max_new_tokens: int,
        temperature: float,
        top_p: float,
    ) -> Generation:
        import torch

        prompt = (
            "You are a kind, non-judgmental support assistant. Respond briefly with empathy "
            "and one practical, gentle suggestion when appropriate. Do not diagnose, provide "
            "medical advice, or claim to be a therapist. If someone may be in immediate danger, "
            "encourage them to contact local emergency services or a crisis support service. "
            f"\n\nUser: {message}\nSupportive response:"
        )
        encoded = self.tokenizer(prompt, return_tensors="pt", truncation=False)
        input_tokens = int(encoded["input_ids"].shape[-1])
        if input_tokens > self.max_input_tokens:
            raise InputTooLongError(
                f"Input is {input_tokens} model tokens; the limit is {self.max_input_tokens}."
            )
        encoded = {key: value.to(self.device) for key, value in encoded.items()}

        generation_options: dict[str, int | float | bool] = {
            "max_new_tokens": max_new_tokens,
            "do_sample": temperature > 0,
        }
        if temperature > 0:
            generation_options["temperature"] = temperature
            generation_options["top_p"] = top_p

        with self._generation_lock, torch.inference_mode():
            output_ids = self.model.generate(**encoded, **generation_options)[0]

        response_ids = [
            int(token_id)
            for token_id in output_ids.tolist()
            if int(token_id) not in self.tokenizer.all_special_ids
        ]
        response = self.tokenizer.decode(response_ids, skip_special_tokens=True).strip()
        if not response:
            raise RuntimeError("The model generated an empty response.")
        return Generation(
            text=response,
            input_tokens=input_tokens,
            output_tokens=len(response_ids),
        )
