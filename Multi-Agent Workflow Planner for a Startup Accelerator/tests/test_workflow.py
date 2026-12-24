import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from accelerator_agents import AcceleratorWorkflow
from accelerator_agents.providers import (
    AnthropicProvider,
    HuggingFaceProvider,
    OllamaProvider,
    OpenAIProvider,
    create_chat_provider,
)


class FakeChatProvider:
    name = "fake"

    def complete(self, system_prompt: str, user_prompt: str) -> str:
        if "market research" in system_prompt:
            return "Pilot adoption should be validated.\nProcurement routes vary by customer."
        return "Help a specific customer solve an urgent, validated workflow problem."


class NumericClaimChatProvider(FakeChatProvider):
    def complete(self, system_prompt: str, user_prompt: str) -> str:
        if "market research" in system_prompt:
            return "1. Adoption may reduce costs by 25%.\n2. Buyers may see results in 24 hours."
        return super().complete(system_prompt, user_prompt)


class AcceleratorWorkflowTests(unittest.TestCase):
    def test_healthtech_workflow_refines_pitch_and_logs_handoffs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            trace_path = Path(directory) / "nested" / "events.jsonl"
            result = AcceleratorWorkflow(trace_path, llm_provider="none").run("healthtech")

            self.assertEqual(len(result["outline"]), 10)
            self.assertEqual(result["revision"], 2)
            self.assertIn("NIH SEED", " ".join(result["outline"][8]["bullets"]))
            self.assertTrue(any("Potential fit:" in bullet for bullet in result["outline"][8]["bullets"]))
            self.assertEqual(
                [entry["agent"] for entry in result["memory"]],
                ["research_agent", "funding_advisor"],
            )
            self.assertEqual(
                [event["agent"] for event in result["trace"] if event["agent"] == "pitch_coach"],
                ["pitch_coach", "pitch_coach"],
            )
            self.assertEqual(result["feedback"], [])

            logged_events = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()]
            self.assertTrue(any(event["event"] == "feedback" for event in logged_events))
            coach_events = [event for event in logged_events if event["agent"] == "pitch_coach"]
            self.assertEqual(len(coach_events[0]["details"]["memory_retrieval"]), 2)
            self.assertEqual(logged_events[-1]["event"], "workflow_completed")

    def test_non_us_region_gets_a_caveated_discovery_route(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = AcceleratorWorkflow(Path(directory) / "events.jsonl", llm_provider="none").run(
                "unknown industry", "Canada"
            )

            funding_slide = result["outline"][8]
            self.assertIn("National or regional innovation-grant discovery", " ".join(funding_slide["bullets"]))
            self.assertIn("no live market research", result["research"]["evidence_note"])

    def test_empty_domain_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            workflow = AcceleratorWorkflow(Path(directory) / "events.jsonl", llm_provider="none")
            with self.assertRaisesRegex(ValueError, "domain must not be empty"):
                workflow.run("   ")

    def test_configured_provider_adds_labeled_research_hypotheses_and_pitch_thesis(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            workflow = AcceleratorWorkflow(
                Path(directory) / "events.jsonl",
                chat_provider=FakeChatProvider(),
            )
            result = workflow.run("healthtech")

            self.assertTrue(
                all(
                    signal.startswith("AI-generated hypothesis")
                    for signal in result["research"]["market_signals"]
                )
            )
            self.assertIn("urgent, validated workflow problem", result["outline"][0]["bullets"][1])

    def test_numeric_claims_from_research_model_are_excluded(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            workflow = AcceleratorWorkflow(
                Path(directory) / "events.jsonl",
                chat_provider=NumericClaimChatProvider(),
            )
            result = workflow.run("healthtech")

            self.assertFalse(
                any(signal.startswith("AI-generated hypothesis") for signal in result["research"]["market_signals"])
            )
            self.assertIn("numeric claims were omitted", result["research"]["evidence_note"])

    def test_provider_factory_selects_explicit_ollama_and_hugging_face(self) -> None:
        with patch.dict(os.environ, {"OLLAMA_MODEL": "llama3.2"}, clear=True):
            self.assertIsInstance(create_chat_provider("ollama"), OllamaProvider)
            self.assertIsNone(create_chat_provider("none"))
            with self.assertRaisesRegex(ValueError, "HF_TOKEN"):
                create_chat_provider("huggingface")

        with patch.dict(os.environ, {"HF_TOKEN": "test-token"}, clear=True):
            self.assertIsInstance(create_chat_provider("huggingface"), HuggingFaceProvider)

    def test_provider_factory_prefers_openai_then_anthropic_credentials(self) -> None:
        with patch.dict(
            os.environ,
            {"OPENAI_API_KEY": "test-openai", "ANTHROPIC_API_KEY": "test-anthropic"},
            clear=True,
        ):
            self.assertIsInstance(create_chat_provider(), OpenAIProvider)
        with patch.dict(os.environ, {"CLAUDE_API_KEY": "test-anthropic"}, clear=True):
            self.assertIsInstance(create_chat_provider(), AnthropicProvider)

    def test_auto_provider_falls_back_to_ollama_then_hugging_face(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with patch("accelerator_agents.providers._ollama_is_available", return_value=True):
                self.assertIsInstance(create_chat_provider(), OllamaProvider)
            with patch("accelerator_agents.providers._ollama_is_available", return_value=False):
                self.assertIsNone(create_chat_provider())

        with patch.dict(os.environ, {"HF_TOKEN": "test-token"}, clear=True):
            with patch("accelerator_agents.providers._ollama_is_available", return_value=False):
                self.assertIsInstance(create_chat_provider(), HuggingFaceProvider)

    def test_ollama_generation_disables_thinking_and_bounds_tokens(self) -> None:
        provider = OllamaProvider()
        with patch.object(
            provider,
            "_post_json",
            return_value={"message": {"content": "A concise generated hypothesis."}},
        ) as post_json:
            response = provider.complete("system", "user")

        payload = post_json.call_args.args[2]
        self.assertEqual(response, "A concise generated hypothesis.")
        self.assertFalse(payload["think"])
        self.assertEqual(payload["options"]["num_predict"], 128)


if __name__ == "__main__":
    unittest.main()
