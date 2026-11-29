import json
from pathlib import Path

import pytest

from agentic_rag import AgenticRAG, Settings, _pdf_tool_config, parse_route


def test_auto_provider_uses_ollama_when_no_openai_key_is_present(
    tmp_path: Path,
) -> None:
    settings = Settings.from_env(tmp_path, environ={})

    assert settings.provider == "ollama"
    assert settings.model == "llama3.2"
    assert settings.embedding_model == "nomic-embed-text"
    assert "using local Ollama" in settings.provider_notice


def test_auto_provider_uses_openai_when_key_is_present(tmp_path: Path) -> None:
    settings = Settings.from_env(
        tmp_path,
        environ={"OPENAI_API_KEY": "test-key"},
    )

    assert settings.provider == "openai"
    assert settings.model == "gpt-4o-mini"
    assert settings.api_key == "test-key"


def test_explicit_openai_without_key_falls_back_to_ollama(
    tmp_path: Path,
) -> None:
    settings = Settings.from_env(
        tmp_path,
        environ={"LLM_PROVIDER": "openai"},
    )

    assert settings.provider == "ollama"
    assert "OPENAI_API_KEY was not found" in settings.provider_notice


def test_ollama_embedding_config_is_local() -> None:
    settings = Settings.from_env(Path("."), environ={})

    assert _pdf_tool_config(settings) == {
        "embedding_model": {
            "provider": "ollama",
            "config": {"model_name": "nomic-embed-text"},
        }
    }


@pytest.mark.parametrize("route", ["pdf", "web", "direct"])
def test_parse_route_accepts_single_route_label(route: str) -> None:
    assert parse_route(route) == route


def test_parse_route_rejects_explanations_and_unknown_labels() -> None:
    with pytest.raises(ValueError, match="expected exactly"):
        parse_route("I think the answer is pdf")
    with pytest.raises(ValueError, match="expected exactly"):
        parse_route("news")


def test_unknown_provider_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="LLM_PROVIDER"):
        Settings.from_env(tmp_path, environ={"LLM_PROVIDER": "unknown"})


def test_web_route_requires_tavily_key_only_when_used(tmp_path: Path) -> None:
    assistant = AgenticRAG(Settings.from_env(tmp_path, environ={}))

    with pytest.raises(RuntimeError, match="TAVILY_API_KEY is required"):
        assistant._web_tool()


def test_interaction_log_records_route_and_outputs(tmp_path: Path) -> None:
    settings = Settings.from_env(
        tmp_path,
        environ={"RAG_LOG_PATH": "logs/trace.jsonl"},
    )
    assistant = AgenticRAG(settings)
    trace = (
        {"stage": "router", "route": "pdf", "output": "pdf"},
        {"stage": "retriever", "route": "pdf", "output": "Cited answer"},
    )

    assistant._write_log("Question", "pdf", trace)

    record = json.loads(settings.log_path.read_text(encoding="utf-8"))
    assert record["question"] == "Question"
    assert record["route"] == "pdf"
    assert record["trace"] == list(trace)
