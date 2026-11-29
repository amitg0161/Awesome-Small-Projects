"""CrewAI router-retriever workflow for PDF and web-grounded answers."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Mapping, cast

BASE_DIR = Path(__file__).resolve().parent
Route = Literal["pdf", "web", "direct"]


@dataclass(frozen=True)
class Settings:
    provider: str
    model: str
    api_key: str
    ollama_base_url: str
    embedding_model: str
    tavily_api_key: str
    pdf_path: Path
    log_path: Path
    provider_notice: str = ""

    @classmethod
    def from_env(
        cls,
        base_dir: Path = BASE_DIR,
        environ: Mapping[str, str] | None = None,
    ) -> Settings:
        if environ is None:
            from dotenv import load_dotenv

            load_dotenv(base_dir / ".env")
            values = os.environ
        else:
            values = environ

        def project_path(variable: str, default: str) -> Path:
            path = Path(values.get(variable, default)).expanduser()
            return path if path.is_absolute() else base_dir / path

        api_key = values.get("OPENAI_API_KEY", "").strip()
        requested_provider = values.get("LLM_PROVIDER", "auto").strip().lower()
        provider_notice = ""
        if requested_provider in {"", "auto"}:
            provider = "openai" if api_key else "ollama"
            if not api_key:
                provider_notice = (
                    "OPENAI_API_KEY was not found; using local Ollama. "
                    "Ensure Ollama is running and the configured models are installed."
                )
        elif requested_provider == "openai" and not api_key:
            provider = "ollama"
            provider_notice = (
                "LLM_PROVIDER requested OpenAI, but OPENAI_API_KEY was not found; "
                "using local Ollama. Ensure Ollama is running and the configured models are installed."
            )
        elif requested_provider in {"openai", "ollama"}:
            provider = requested_provider
        else:
            raise ValueError("LLM_PROVIDER must be 'auto', 'openai', or 'ollama'.")

        if provider == "openai":
            model = values.get("OPENAI_MODEL", "gpt-4o-mini").strip()
            embedding_model = values.get(
                "OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"
            ).strip()
        else:
            model = values.get("OLLAMA_MODEL", "llama3.2").strip()
            embedding_model = values.get(
                "OLLAMA_EMBEDDING_MODEL", "nomic-embed-text"
            ).strip()

        settings = cls(
            provider=provider,
            model=model,
            api_key=api_key,
            ollama_base_url=values.get(
                "OLLAMA_BASE_URL", "http://localhost:11434"
            ).strip(),
            embedding_model=embedding_model,
            tavily_api_key=values.get("TAVILY_API_KEY", "").strip(),
            pdf_path=project_path("RAG_PDF_PATH", "knowledge/source.pdf"),
            log_path=project_path("RAG_LOG_PATH", "logs/interactions.jsonl"),
            provider_notice=provider_notice,
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if self.provider not in {"openai", "ollama"}:
            raise ValueError("LLM provider must be 'openai' or 'ollama'.")
        if self.provider == "openai" and not self.api_key:
            raise ValueError("OPENAI_API_KEY is required for the OpenAI provider.")
        if not self.model:
            raise ValueError("The configured chat model cannot be empty.")
        if not self.embedding_model:
            raise ValueError("The configured embedding model cannot be empty.")
        if not self.ollama_base_url:
            raise ValueError("OLLAMA_BASE_URL cannot be empty.")


@dataclass(frozen=True)
class AnswerResult:
    route: Route
    answer: str
    trace: tuple[dict[str, str], ...]


def parse_route(output: str) -> Route:
    """Accept only the router's requested single-label response."""
    normalized = output.strip().strip("` \t\r\n").lower()
    if normalized.endswith("."):
        normalized = normalized[:-1].strip()
    if normalized not in {"pdf", "web", "direct"}:
        raise ValueError(
            f"Router returned {output!r}; expected exactly 'pdf', 'web', or 'direct'."
        )
    return cast(Route, normalized)


def _pdf_tool_config(settings: Settings) -> dict[str, object]:
    return {
        "embedding_model": {
            "provider": settings.provider,
            "config": {"model_name": settings.embedding_model},
        }
    }


class AgenticRAG:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings.from_env()
        self.settings.validate()

    def _llm(self):
        from crewai import LLM

        if self.settings.provider == "openai":
            return LLM(
                model=f"openai/{self.settings.model}",
                api_key=self.settings.api_key,
                temperature=0,
            )
        return LLM(
            model=f"ollama/{self.settings.model}",
            base_url=self.settings.ollama_base_url,
            temperature=0,
            context_window_size=8192,
        )

    def _pdf_tool(self):
        if not self.settings.pdf_path.is_file():
            raise FileNotFoundError(
                f"PDF not found at {self.settings.pdf_path}. "
                "Set RAG_PDF_PATH or place a PDF at knowledge/source.pdf."
            )

        from crewai_tools import PDFSearchTool

        return PDFSearchTool(
            pdf=str(self.settings.pdf_path),
            config=_pdf_tool_config(self.settings),
        )

    def _web_tool(self):
        if not self.settings.tavily_api_key:
            raise RuntimeError(
                "TAVILY_API_KEY is required for web searches. "
                "PDF and direct-answer routes do not need it."
            )

        from crewai.tools import BaseTool
        from langchain_community.tools.tavily_search import TavilySearchResults
        from langchain_community.utilities.tavily_search import TavilySearchAPIWrapper
        from pydantic import BaseModel, Field

        class SearchInput(BaseModel):
            query: str = Field(..., description="A focused web search query.")

        class TavilyWebSearchTool(BaseTool):
            name: str = "Tavily web search"
            description: str = (
                "Search the web for current information. Return source titles, "
                "URLs, and relevant excerpts."
            )
            args_schema: type[BaseModel] = SearchInput

            def _run(self, query: str) -> str:
                wrapper = TavilySearchAPIWrapper(
                    tavily_api_key=self_api_key
                )
                search = TavilySearchResults(
                    max_results=5,
                    api_wrapper=wrapper,
                    include_answer=False,
                )
                results = search.invoke({"query": query})
                return json.dumps(results, ensure_ascii=False)

        self_api_key = self.settings.tavily_api_key
        return TavilyWebSearchTool()

    @staticmethod
    def _run_crew(agent, task, question: str) -> str:
        from crewai import Crew, Process

        result = Crew(
            agents=[agent],
            tasks=[task],
            process=Process.sequential,
            verbose=False,
        ).kickoff(inputs={"question": question})
        return str(getattr(result, "raw", result)).strip()

    def _route(self, question: str, llm) -> tuple[Route, str]:
        from crewai import Agent, Task

        router = Agent(
            role="Router Agent",
            goal="Choose the best source for each user question.",
            backstory=(
                "You route questions to the attached PDF, current web search, "
                "or a direct answer when no retrieval is needed."
            ),
            llm=llm,
            allow_delegation=False,
            max_iter=1,
            verbose=False,
        )
        task = Task(
            description=(
                "Classify the question below. Choose 'pdf' when it asks about "
                "the attached document, 'web' for current or time-sensitive "
                "facts, and 'direct' for general questions needing no retrieval. "
                "Return exactly one lowercase label and nothing else.\n\n"
                "Question: {question}"
            ),
            expected_output="Exactly one label: pdf, web, or direct.",
            agent=router,
        )
        output = self._run_crew(router, task, question)
        return parse_route(output), output

    def _retrieve_and_answer(self, question: str, route: Route, llm) -> str:
        from crewai import Agent, Task

        tools = []
        if route == "pdf":
            tools = [self._pdf_tool()]
        elif route == "web":
            tools = [self._web_tool()]

        retriever = Agent(
            role="Retriever Agent",
            goal="Answer the question accurately using the selected source.",
            backstory=(
                "You use only the retrieval tool selected for this question. "
                "You do not invent facts, quotations, page numbers, or URLs."
            ),
            tools=tools,
            llm=llm,
            allow_delegation=False,
            max_iter=3,
            verbose=False,
        )
        source_instructions = {
            "pdf": (
                "Search the attached PDF. Ground the answer only in the returned "
                "passages. Cite the PDF filename and page when the tool provides them."
            ),
            "web": (
                "Use web search for up-to-date facts. Ground the answer in its results "
                "and cite the result URLs."
            ),
            "direct": (
                "No retrieval is required. Answer general, non-time-sensitive "
                "knowledge cautiously and state uncertainty."
            ),
        }
        task = Task(
            description=(
                f"Answer the user question. The router selected the {route} path. "
                f"{source_instructions[route]} If the source does not contain enough "
                "evidence, say so instead of guessing.\n\nQuestion: {{question}}"
            ),
            expected_output=(
                "A concise, source-grounded answer with citations where applicable."
            ),
            agent=retriever,
        )
        return self._run_crew(retriever, task, question)

    def run(self, question: str) -> AnswerResult:
        question = question.strip()
        if not question:
            raise ValueError("Question cannot be empty.")

        llm = self._llm()
        route, router_output = self._route(question, llm)
        answer = self._retrieve_and_answer(question, route, llm)
        trace = (
            {"stage": "router", "route": route, "output": router_output},
            {"stage": "retriever", "route": route, "output": answer},
        )
        self._write_log(question, route, trace)
        return AnswerResult(route=route, answer=answer, trace=trace)

    def _write_log(
        self, question: str, route: Route, trace: tuple[dict[str, str], ...]
    ) -> None:
        self.settings.log_path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "question": question,
            "route": route,
            "trace": trace,
        }
        with self.settings.log_path.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(record, ensure_ascii=False) + "\n")
