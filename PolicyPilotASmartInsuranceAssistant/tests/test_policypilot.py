import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from assistant import PolicyPilot
from config import ConfigurationError, select_provider, timeout_from
from documents import load_document
from evidence import retrieve_policy_evidence
from llm_client import ANSWER_SCHEMA, INTENT_SCHEMA, LLMError, UnifiedLLMClient, validate_schema
from tools import claim_document_checker


class FakeLLM:
    def __init__(self, intent="policy"):
        self.intent = intent
        self.calls = 0

    def complete_structured(self, system_prompt, user_prompt, schema):
        self.calls += 1
        if schema is INTENT_SCHEMA:
            return {"intent": self.intent, "reason": "Matched the supplied test scenario."}
        return {"answer": "Test answer.", "reason": "Based on the supplied evidence."}


class PolicyPilotTests(unittest.TestCase):
    def test_claims_complete_document_runs_both_tools(self):
        document = load_document(ROOT / "documents" / "claims" / "claim_form.txt")
        result = PolicyPilot(FakeLLM("claims")).run("claims_handler", "Check this claim", document)
        self.assertIn("claim_document_checker", result["tool_results"])
        self.assertIn("deductible_calculator", result["tool_results"])
        self.assertIn("LICENSED_CLAIMS_HANDLER_REFERRAL", result["risk_flags"])

    def test_claims_missing_fields_skip_tools(self):
        document = load_document(ROOT / "documents" / "claims" / "claim_form_missing_fields.txt")
        result = PolicyPilot(FakeLLM("claims")).run("claims_handler", "Check this claim", document)
        self.assertEqual(result["tool_results"]["skipped"]["reason"],
                         "missing_required_claim_information")
        self.assertNotIn("claim_document_checker", result["tool_results"])
        self.assertNotIn("deductible_calculator", result["tool_results"])

    def test_underwriting_document_runs_referral_checker(self):
        document = load_document(ROOT / "examples" / "underwriting_application.json")
        result = PolicyPilot(FakeLLM("underwriting")).run("underwriter", "Review this", document)
        self.assertIn("underwriting_referral_checker", result["tool_results"])
        self.assertIn("CUSTOMER_FACING_LANGUAGE_REQUIRED", result["risk_flags"])

    def test_policy_evidence_excludes_unrelated_policy(self):
        evidence = retrieve_policy_evidence("POL-AUTO-204", ROOT / "examples" / "policy_records.json")
        numbers = {item.get("policy_number") for item in evidence}
        self.assertIn("POL-AUTO-204", numbers)
        self.assertNotIn("POL-HOME-310", numbers)
        self.assertTrue(any(item["record_type"] == "general" for item in evidence))

    def test_trace_is_in_required_order(self):
        result = PolicyPilot(FakeLLM("policy")).run("policy_staff", "What is covered?", policy_number="POL-AUTO-204")
        stages = [entry["stage"] for entry in result["trace"]]
        self.assertEqual(stages, [
            "configuration", "intent_classification", "document_processing",
            "evidence_retrieval", "tool_execution", "risk_flagging", "response_generation",
        ])
        self.assertEqual([entry["llm_used"] for entry in result["trace"]],
                         [False, True, False, False, False, False, True])

    def test_unconfigured_client_is_rejected(self):
        with self.assertRaises(RuntimeError):
            PolicyPilot(None)

    def test_timeout_validation(self):
        for value in (None, "", "0", "-1", "not-a-number", "inf"):
            environ = {} if value is None else {"LLM_TIMEOUT": value}
            with self.assertRaises(ConfigurationError):
                timeout_from(environ)

    def test_schema_validation_rejects_invalid_output(self):
        with self.assertRaises(LLMError):
            validate_schema({"intent": "other", "reason": "x"}, INTENT_SCHEMA)

    def test_provider_defaults_to_ollama(self):
        self.assertEqual(select_provider({}), "ollama")


class LiveTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("RUN_LIVE_LLM_TEST") == "1", "explicit live-test opt-in required")
    def test_live_llm(self):
        from config import load_env
        from llm_client import create_llm_client

        load_env()
        provider = os.getenv("LIVE_LLM_PROVIDER", "").strip().lower()
        if not provider:
            provider = os.getenv("LLM_PROVIDER", "").strip().lower()
        if provider:
            os.environ["LLM_PROVIDER"] = provider

        credential_names = {
            "openai": "OPENAI_API_KEY",
            "azure": "AZURE_OPENAI_API_KEY",
            "claude": "ANTHROPIC_API_KEY",
        }
        if provider not in credential_names:
            self.skipTest("Live test requires LIVE_LLM_PROVIDER=openai, azure, or claude.")
        credential = os.getenv(credential_names[provider])
        if not credential or credential.strip().lower() in {"", "changeme", "your_api_key", "your-api-key"}:
            self.skipTest("{} is required for the {} live test.".format(credential_names[provider], provider))
        client = create_llm_client()
        result = client.complete_structured("Return only valid JSON.", "Return intent=policy and reason=test.", INTENT_SCHEMA)
        self.assertIn(result["intent"], ("claims", "underwriting", "policy"))


if __name__ == "__main__":
    unittest.main()
