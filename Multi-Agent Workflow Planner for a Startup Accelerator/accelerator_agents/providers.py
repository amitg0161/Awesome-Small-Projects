"""Optional chat model providers with credential-aware fallback selection."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv

load_dotenv()


class ChatProvider:
    """Minimal synchronous chat completion interface."""

    name = "base"

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError

    @staticmethod
    def _post_json(url: str, headers: dict[str, str], payload: dict[str, Any]) -> dict[str, Any]:
        request = Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        try:
            with urlopen(request, timeout=120) as response:
                body = response.read().decode("utf-8")
        except HTTPError as error:
            raise RuntimeError(
                "The configured model service rejected the request (HTTP {}).".format(error.code)
            ) from error
        except (URLError, TimeoutError) as error:
            raise RuntimeError("Could not reach the configured {} model service.".format(url)) from error
        try:
            result = json.loads(body)
        except json.JSONDecodeError as error:
            raise RuntimeError("The configured model service returned invalid JSON.") from error
        if not isinstance(result, dict):
            raise RuntimeError("The configured model service returned an unexpected response.")
        return result


class OpenAIProvider(ChatProvider):
    name = "openai"

    def __init__(self) -> None:
        self.api_key = os.environ["OPENAI_API_KEY"]

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        result = self._post_json(
            os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1/chat/completions"),
            {"Authorization": "Bearer " + self.api_key},
            {
                "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.4,
            },
        )
        return _openai_content(result)


class AnthropicProvider(ChatProvider):
    name = "anthropic"

    def __init__(self) -> None:
        self.api_key = os.getenv("ANTHROPIC_API_KEY") or os.getenv("CLAUDE_API_KEY", "")

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        result = self._post_json(
            os.getenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com/v1/messages"),
            {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
            {
                "model": os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-latest"),
                "max_tokens": 700,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
                "temperature": 0.4,
            },
        )
        content = result.get("content")
        if not isinstance(content, list):
            raise RuntimeError("Anthropic returned no message content.")
        text = "".join(
            block["text"]
            for block in content
            if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
        )
        if not text:
            raise RuntimeError("Anthropic returned no text content.")
        return text.strip()


class OllamaProvider(ChatProvider):
    name = "ollama"

    def __init__(self) -> None:
        self.base_url = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        self.model = os.getenv("OLLAMA_MODEL", "llama3.2")

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        result = self._post_json(
            self.base_url + "/api/chat",
            {},
            {
                "model": self.model,
                "stream": False,
                "think": False,
                "options": {
                    "num_predict": int(os.getenv("OLLAMA_NUM_PREDICT", "128")),
                },
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            },
        )
        message = result.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise RuntimeError("Ollama returned no message content.")
        return message["content"].strip()


class HuggingFaceProvider(ChatProvider):
    name = "huggingface"

    def __init__(self) -> None:
        self.token = os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACEHUB_API_TOKEN", "")

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        model = os.getenv("HF_MODEL", "Qwen/Qwen2.5-7B-Instruct")
        result = self._post_json(
            os.getenv("HF_BASE_URL", "https://router.huggingface.co/v1/chat/completions"),
            {"Authorization": "Bearer " + self.token} if self.token else {},
            {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.4,
                "max_tokens": 700,
            },
        )
        return _openai_content(result)


def _openai_content(result: dict[str, Any]) -> str:
    choices = result.get("choices")
    if not isinstance(choices, list) or not choices:
        raise RuntimeError("The chat-completions service returned no choices.")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("The chat-completions service returned no text content.")
    return content.strip()


def create_chat_provider(provider: str | None = None) -> ChatProvider | None:
    """Create an explicitly requested provider or select one from environment config.

    In automatic mode OpenAI and Anthropic credentials take priority. Without either,
    a reachable local Ollama server is preferred; Hugging Face is next when configured.
    No configured provider means the workflow uses its deterministic built-in profiles.
    """
    selected = (provider or os.getenv("ACCELERATOR_LLM_PROVIDER", "auto")).strip().casefold()
    if selected in {"none", "off", "disabled"}:
        return None

    if selected == "auto":
        if os.getenv("OPENAI_API_KEY"):
            selected = "openai"
        elif os.getenv("ANTHROPIC_API_KEY") or os.getenv("CLAUDE_API_KEY"):
            selected = "anthropic"
        elif _ollama_is_available():
            selected = "ollama"
        elif os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACEHUB_API_TOKEN"):
            selected = "huggingface"
        else:
            return None

    providers: dict[str, type[ChatProvider]] = {
        "openai": OpenAIProvider,
        "anthropic": AnthropicProvider,
        "claude": AnthropicProvider,
        "ollama": OllamaProvider,
        "huggingface": HuggingFaceProvider,
        "hf": HuggingFaceProvider,
    }
    factory = providers.get(selected)
    if factory is None:
        raise ValueError(
            "Unknown LLM provider {!r}; choose auto, openai, anthropic, ollama, huggingface, or none.".format(
                selected
            )
        )
    if selected == "openai" and not os.getenv("OPENAI_API_KEY"):
        raise ValueError("OPENAI_API_KEY is required for the OpenAI provider.")
    if selected in {"anthropic", "claude"} and not (
        os.getenv("ANTHROPIC_API_KEY") or os.getenv("CLAUDE_API_KEY")
    ):
        raise ValueError("ANTHROPIC_API_KEY (or CLAUDE_API_KEY) is required for Anthropic.")
    if selected in {"huggingface", "hf"} and not (
        os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACEHUB_API_TOKEN")
    ):
        raise ValueError("HF_TOKEN (or HUGGINGFACEHUB_API_TOKEN) is required for Hugging Face.")
    return factory()


def _ollama_is_available() -> bool:
    """Check for an already-running local Ollama server without starting a process."""
    request = Request(os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/api/tags")
    try:
        with urlopen(request, timeout=0.5) as response:
            return 200 <= response.status < 300
    except (URLError, TimeoutError):
        return False
