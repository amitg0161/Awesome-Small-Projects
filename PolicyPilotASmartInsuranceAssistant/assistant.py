import json

from llm_client import ANSWER_SCHEMA, INTENT_SCHEMA


INTENT_PROMPT = "Classify the insurance user question as claims, underwriting, or policy. Return JSON with intent and reason."


class PolicyPilot:
    def __init__(self, llm_client, evidence_records=None):
        if llm_client is None:
            raise RuntimeError("No LLM client is configured.")
        self.llm = llm_client
        self.evidence_records = evidence_records

    def run(self, role, query, document=None, policy_number=None):
        trace = []
        trace.append({"stage": "configuration", "status": "ok", "llm_used": False})

        classification = self.llm.complete_structured(
            INTENT_PROMPT,
            "Role: {}\nQuestion: {}".format(role, query),
            INTENT_SCHEMA,
        )
        intent = classification["intent"]
        trace.append({"stage": "intent_classification", "status": "ok",
                      "llm_used": True, "intent": intent})

        trace.append({"stage": "document_processing", "status": "ok" if document else "skipped",
                      "llm_used": False})

        evidence = []
        tool_results = {}
        if intent == "policy":
            from evidence import retrieve_policy_evidence
            evidence = retrieve_policy_evidence(policy_number, self.evidence_records)
        elif document:
            evidence = [{"document": document.get("path"), "format": document.get("format")}]
        trace.append({"stage": "evidence_retrieval", "status": "ok",
                      "llm_used": False, "count": len(evidence)})

        if intent == "claims" and document:
            from tools import (
                claim_document_checker,
                deductible_calculator,
                missing_claim_required_fields,
            )
            missing_fields = missing_claim_required_fields(document)
            if missing_fields:
                tool_results["skipped"] = {
                    "reason": "missing_required_claim_information",
                    "missing_fields": missing_fields,
                }
            else:
                checker = claim_document_checker(document)
                tool_results["claim_document_checker"] = checker
                if checker["status"] == "complete":
                    tool_results["deductible_calculator"] = deductible_calculator(document)
        elif intent == "underwriting" and document:
            from tools import underwriting_referral_checker
            tool_results["underwriting_referral_checker"] = underwriting_referral_checker(document)
        trace.append({"stage": "tool_execution", "status": "ok",
                      "llm_used": False, "tools": list(tool_results)})

        risk_flags = []
        if intent == "underwriting":
            risk_flags.append("CUSTOMER_FACING_LANGUAGE_REQUIRED")
        if intent == "claims":
            risk_flags.append("NO_FINAL_CLAIM_DECISION")
            risk_flags.append("LICENSED_CLAIMS_HANDLER_REFERRAL")
        trace.append({"stage": "risk_flagging", "status": "ok",
                      "llm_used": False, "risk_flags": risk_flags})

        context = {
            "role": role, "query": query, "intent": intent,
            "intent_reason": classification["reason"],
            "evidence": evidence, "tool_results": tool_results,
            "risk_flags": risk_flags,
        }
        generated = self.llm.complete_structured(
            "Use the supplied insurance evidence to answer clearly and include the required risk wording. Return JSON with answer and reason.",
            json.dumps(context),
            ANSWER_SCHEMA,
        )
        trace.append({"stage": "response_generation", "status": "ok", "llm_used": True})

        if intent == "claims" and "LICENSED_CLAIMS_HANDLER_REFERRAL" in risk_flags:
            if "licensed claims handler" not in generated["answer"].lower():
                generated["answer"] += " Please consult a licensed claims handler for a final claim decision."
        if intent == "underwriting" and "CUSTOMER_FACING_LANGUAGE_REQUIRED" in risk_flags:
            generated["answer"] = generated["answer"].replace("refer", "review")
        return {
            "intent": intent,
            "intent_reason": classification["reason"],
            "answer": generated["answer"],
            "answer_reason": generated["reason"],
            "evidence": evidence,
            "risk_flags": risk_flags,
            "tool_results": tool_results,
            "trace": trace,
        }
