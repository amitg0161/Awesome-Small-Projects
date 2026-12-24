"""LangGraph workflow for drafting a startup pitch outline."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypedDict
from uuid import uuid4

from langgraph.graph import END, START, StateGraph

from .memory import index_context, retrieve_context
from .providers import ChatProvider, create_chat_provider


class WorkflowState(TypedDict):
    startup_domain: str
    region: str
    research: dict[str, Any]
    funding: dict[str, Any]
    outline: list[dict[str, Any]]
    feedback: list[str]
    revision: int
    trace: list[dict[str, Any]]
    memory: list[dict[str, Any]]
    session_id: str


_DOMAIN_PROFILES: dict[str, dict[str, Any]] = {
    "healthtech": {
        "keywords": ("healthtech", "health tech", "digital health", "medtech", "biotech", "healthcare"),
        "customer_problem": "Care teams and patients face fragmented workflows, access barriers, and costly coordination.",
        "market_signals": [
            "Healthcare buyers are prioritizing measurable workflow efficiency and better-connected care.",
            "Adoption depends on fitting existing clinical, payment, and data workflows.",
        ],
        "opportunity": "Focus on a narrow clinical or operational workflow with a measurable outcome and a clear buyer.",
        "risks": "Clinical validation, privacy, procurement cycles, and regulatory requirements can slow adoption.",
        "validation_questions": [
            "Which user and budget owner experiences the problem most acutely?",
            "What evidence would demonstrate a meaningful clinical or operational improvement?",
        ],
    },
    "fintech": {
        "keywords": ("fintech", "financial technology", "payments", "banking", "insurtech"),
        "customer_problem": "Consumers and businesses encounter friction, limited transparency, or high costs in financial workflows.",
        "market_signals": [
            "Customers expect faster, more embedded digital financial experiences.",
            "Trust, fraud controls, and integration with incumbent systems strongly influence adoption.",
        ],
        "opportunity": "Target one costly financial workflow and prove improvements in conversion, time, or loss rates.",
        "risks": "Licensing, data protection, fraud exposure, and partner dependencies vary by product and jurisdiction.",
        "validation_questions": [
            "Who controls the budget and what measurable financial workflow is currently underserved?",
            "Which compliance obligations and integrations apply in the target market?",
        ],
    },
    "climate": {
        "keywords": ("climate", "cleantech", "clean energy", "renewable", "energy", "sustainability"),
        "customer_problem": "Organizations need practical ways to reduce energy use, emissions, or climate-related operating risk.",
        "market_signals": [
            "Buyers increasingly evaluate solutions against operating costs and emissions goals.",
            "Deployment economics, infrastructure access, and policy incentives can determine adoption.",
        ],
        "opportunity": "Quantify a customer-level cost or emissions improvement and identify who pays for deployment.",
        "risks": "Hardware scale-up, long sales cycles, project financing, and policy changes can affect growth.",
        "validation_questions": [
            "What independently verifiable cost or emissions reduction does a pilot achieve?",
            "Who owns the deployment budget and what infrastructure is required?",
        ],
    },
    "agriculture": {
        "keywords": ("agriculture", "agtech", "agrifood", "agri-food", "foodtech", "farming"),
        "customer_problem": "Producers and food businesses operate with pressure on yield, resource use, and supply-chain reliability.",
        "market_signals": [
            "Solutions need to fit seasonal operations and demonstrate value under real production conditions.",
            "Data interoperability and distribution partnerships can shape adoption across the food system.",
        ],
        "opportunity": "Start with a specific crop, operation, or supply-chain bottleneck and test economics in the field.",
        "risks": "Seasonality, fragmented buyers, field validation, and regional operating differences affect deployment.",
        "validation_questions": [
            "Which producer or supply-chain segment has the clearest urgent need and budget?",
            "What field trial would establish a repeatable return on investment?",
        ],
    },
    "education": {
        "keywords": ("edtech", "education", "learning", "school", "training"),
        "customer_problem": "Learners and educators need more effective, accessible ways to deliver and measure learning.",
        "market_signals": [
            "Institutions and learners expect flexible digital experiences with demonstrable outcomes.",
            "Adoption is shaped by procurement, accessibility, educator workflows, and learner data safeguards.",
        ],
        "opportunity": "Choose a learner segment and outcome, then measure improvement against current practice.",
        "risks": "Institutional procurement, evidence of learning impact, and student privacy can constrain adoption.",
        "validation_questions": [
            "Who is the buyer, user, and decision-maker for the first deployment?",
            "Which learning outcome can be measured in a short pilot?",
        ],
    },
    "software": {
        "keywords": ("saas", "software", "artificial intelligence", "machine learning", "ai", "developer tools"),
        "customer_problem": "Teams spend time on repetitive or disconnected workflows that limit productivity and visibility.",
        "market_signals": [
            "Buyers seek measurable productivity gains while scrutinizing integration and ongoing software costs.",
            "Products need a clear workflow advantage to stand out in crowded software categories.",
        ],
        "opportunity": "Own a specific workflow, demonstrate repeat usage, and show a credible path to distribution.",
        "risks": "Competition, customer acquisition costs, data governance, and platform dependencies require validation.",
        "validation_questions": [
            "Which recurring task is painful enough for a customer to pay to improve?",
            "What usage or retention signal would show the product is part of the customer workflow?",
        ],
    },
}

_US_FUNDING_PROGRAMS = {
    "sbir": {
        "name": "U.S. SBIR/STTR programs",
        "focus": "Federal research and development with commercialization potential",
        "fit": "Consider when the startup has a technical R&D project that aligns with an agency solicitation.",
        "eligibility": "Check the relevant agency solicitation, company and ownership rules, project scope, and deadlines.",
        "source": "https://www.sbir.gov/",
    },
    "nsf": {
        "name": "NSF America's Seed Fund",
        "focus": "Early-stage deep technology with significant technical risk",
        "fit": "Potential route for a science- or engineering-led product with a strong technical innovation component.",
        "eligibility": "Confirm current NSF topic fit, U.S. small-business requirements, and application windows.",
        "source": "https://seedfund.nsf.gov/",
    },
    "nih": {
        "name": "NIH SEED (SBIR/STTR)",
        "focus": "Biomedical and health-related research and commercialization",
        "fit": "Potential route when the product addresses an NIH-relevant health or biomedical research need.",
        "eligibility": "Check the active NIH notice, institute fit, company requirements, and clinical evidence expectations.",
        "source": "https://seed.nih.gov/",
    },
    "doe": {
        "name": "DOE Office of Science SBIR/STTR",
        "focus": "Energy, physical sciences, and related technology research",
        "fit": "Potential route for an energy or climate technology aligned with a current DOE topic.",
        "eligibility": "Confirm the current topic, agency scope, company requirements, and solicitation dates.",
        "source": "https://science.osti.gov/sbir",
    },
    "usda": {
        "name": "USDA NIFA SBIR",
        "focus": "Agriculture, food systems, and related innovation",
        "fit": "Potential route for an agriculture or food innovation aligned with a current NIFA topic.",
        "eligibility": "Check the current topic areas, U.S. small-business rules, and application schedule.",
        "source": "https://www.nifa.usda.gov/grants/programs/small-business-innovation-research-program-sbir",
    },
}


def _domain_family(domain: str) -> str:
    normalized = domain.casefold()
    for family, profile in _DOMAIN_PROFILES.items():
        if any(re.search(r"\b" + re.escape(keyword) + r"\b", normalized) for keyword in profile["keywords"]):
            return family
    return "general"


def _is_united_states(region: str) -> bool:
    return region.strip().casefold() in {
        "us",
        "u.s.",
        "usa",
        "u.s.a.",
        "united states",
        "united states of america",
    }


class AcceleratorWorkflow:
    """Run research, funding, pitch, and peer-review agents as a LangGraph."""

    def __init__(
        self,
        trace_path: str | Path = "workflow_trace.jsonl",
        llm_provider: str | None = None,
        chat_provider: ChatProvider | None = None,
    ) -> None:
        self.trace_path = Path(trace_path)
        self.chat_provider = chat_provider or create_chat_provider(llm_provider)
        builder = StateGraph(WorkflowState)
        builder.add_node("research_agent", self._research_agent)
        builder.add_node("funding_advisor", self._funding_advisor)
        builder.add_node("pitch_coach", self._pitch_coach)
        builder.add_node("peer_review", self._peer_review)
        builder.add_edge(START, "research_agent")
        builder.add_edge("research_agent", "funding_advisor")
        builder.add_edge("funding_advisor", "pitch_coach")
        builder.add_edge("pitch_coach", "peer_review")
        builder.add_conditional_edges(
            "peer_review",
            self._review_route,
            {"refine": "pitch_coach", "finish": END},
        )
        self._graph = builder.compile()

    def run(self, startup_domain: str, region: str = "United States") -> dict[str, Any]:
        """Generate a pitch outline and return outputs plus the observable trace."""
        domain = startup_domain.strip()
        location = region.strip()
        if not domain:
            raise ValueError("Startup domain must not be empty.")
        if not location:
            raise ValueError("Region must not be empty.")

        session_id = uuid4().hex
        initial_state: WorkflowState = {
            "startup_domain": domain,
            "region": location,
            "research": {},
            "funding": {},
            "outline": [],
            "feedback": [],
            "revision": 0,
            "trace": [],
            "memory": [],
            "session_id": session_id,
        }
        self._write_log(
            {
                "timestamp": self._timestamp(),
                "session_id": session_id,
                "agent": "orchestrator",
                "event": "workflow_started",
                "inputs": {"startup_domain": domain, "region": location},
            }
        )
        result = self._graph.invoke(initial_state, config={"recursion_limit": 8})
        final_event = self._event(
            result,
            "orchestrator",
            "workflow_completed",
            "Pitch outline completed after {} pitch-coach pass(es).".format(result["revision"]),
            {"slide_count": len(result["outline"]), "revision": result["revision"]},
        )
        result["trace"].append(final_event)
        self._write_log(final_event)
        return result

    def _research_agent(self, state: WorkflowState) -> dict[str, Any]:
        family = _domain_family(state["startup_domain"])
        profile = _DOMAIN_PROFILES.get(family)
        if profile is None:
            research = {
                "domain_family": family,
                "customer_problem": "The target customer experiences an important workflow, access, cost, or reliability problem.",
                "market_signals": [
                    "Customer priorities and adoption patterns need validation for this specific industry.",
                    "A focused initial segment can make customer discovery and product testing more actionable.",
                ],
                "opportunity": "Identify a narrow customer segment, quantify the problem, and test willingness to pay.",
                "risks": "Market size, regulation, competition, and buying behavior have not been researched for this domain.",
                "validation_questions": [
                    "Which customer segment has the most urgent unmet need?",
                    "What evidence would show the solution is better than the customer's current alternative?",
                ],
                "evidence_note": "Directional discovery hypotheses only; no live market research or sourcing was performed.",
            }
        else:
            research = {
                "domain_family": family,
                "customer_problem": profile["customer_problem"],
                "market_signals": profile["market_signals"],
                "opportunity": profile["opportunity"],
                "risks": profile["risks"],
                "validation_questions": profile["validation_questions"],
                "evidence_note": "Directional discovery hypotheses only; validate with current, domain-specific sources and customers.",
            }

        if self.chat_provider is not None:
            prompt = (
                "Startup domain: {}\n"
                "Known customer problem: {}\n"
                "Initial opportunity: {}\n"
                "Return exactly two concise, domain-specific market opportunity hypotheses, "
                "separated by newlines. Do not include numbers, percentages, time estimates, performance results, "
                "market sizes, citations, or factual claims presented as verified."
            ).format(state["startup_domain"], research["customer_problem"], research["opportunity"])
            generated = self.chat_provider.complete(
                "You are a startup market research assistant. Your output is unverified discovery hypotheses, not live research.",
                prompt,
            )
            generated_hypotheses = []
            omitted_numeric_claim = False
            for line in generated.splitlines():
                hypothesis = re.sub(r"^\s*(?:[-*]\s*|\d+[.)]\s*)", "", line.strip())
                if not hypothesis:
                    continue
                if re.search(r"\d", hypothesis):
                    omitted_numeric_claim = True
                    continue
                generated_hypotheses.append(hypothesis)
            research["market_signals"] = [
                "AI-generated hypothesis (validate): " + hypothesis
                for hypothesis in generated_hypotheses[:3]
            ] or research["market_signals"]
            research["evidence_note"] += " AI-generated hypotheses require independent validation."
            if omitted_numeric_claim:
                research["evidence_note"] += " Generated lines containing numeric claims were omitted."

        memory = state["memory"] + [index_context("research_agent", research)]
        event = self._event(
            state,
            "research_agent",
            "agent_handoff",
            "Shared domain profile, customer problem, market signals, risks, and validation questions with Funding Advisor.",
            {
                "domain_family": family,
                "market_signal_count": len(research["market_signals"]),
                "memory_entries": len(memory),
                "llm_provider": self.chat_provider.name if self.chat_provider else None,
            },
        )
        self._write_log(event)
        return {"research": research, "memory": memory, "trace": state["trace"] + [event]}

    def _funding_advisor(self, state: WorkflowState) -> dict[str, Any]:
        research_context = retrieve_context(
            state["memory"],
            "research_agent",
            "customer problem, market signals, opportunity, industry risks, validation questions",
        )
        family = research_context["content"]["domain_family"]
        recommendations: list[dict[str, str]] = []
        if _is_united_states(state["region"]):
            if family in {"healthtech"}:
                recommendations.append(_US_FUNDING_PROGRAMS["nih"])
            if family in {"climate"}:
                recommendations.append(_US_FUNDING_PROGRAMS["doe"])
            if family in {"agriculture"}:
                recommendations.append(_US_FUNDING_PROGRAMS["usda"])
            if family in {"software"}:
                recommendations.append(_US_FUNDING_PROGRAMS["nsf"])
            recommendations.append(_US_FUNDING_PROGRAMS["sbir"])
            funding_note = "U.S. programs are leads to investigate, not eligibility determinations or awards."
        else:
            recommendations.append(
                {
                    "name": "National or regional innovation-grant discovery",
                    "focus": "Public startup, research, or commercialization support in the founder's jurisdiction",
                    "fit": "Use local innovation agencies and grant directories to find programs matching the domain and stage.",
                    "eligibility": "Verify jurisdiction, company stage, ownership, matching-fund rules, current deadlines, and topic fit.",
                    "source": "Not curated; consult the official innovation agency for the founder's region.",
                }
            )
            funding_note = (
                "No country-specific grant database is built into this demo; verify options with the founder's "
                "official national or regional agency."
            )

        funding = {"recommendations": recommendations, "note": funding_note}
        memory = state["memory"] + [index_context("funding_advisor", funding)]
        event = self._event(
            state,
            "funding_advisor",
            "agent_handoff",
            "Matched candidate funding routes to the research domain and passed fit and eligibility checks to Pitch Coach.",
            {
                "recommendations": [item["name"] for item in recommendations],
                "region": state["region"],
                "research_memory_similarity": research_context["similarity"],
                "memory_entries": len(memory),
            },
        )
        self._write_log(event)
        return {"funding": funding, "memory": memory, "trace": state["trace"] + [event]}

    def _pitch_coach(self, state: WorkflowState) -> dict[str, Any]:
        research_context = retrieve_context(
            state["memory"],
            "research_agent",
            "customer problem market trends opportunity risks and validation",
        )
        funding_context = retrieve_context(
            state["memory"],
            "funding_advisor",
            "funding grants program recommendation fit and eligibility",
        )
        research = research_context["content"]
        funding = funding_context["content"]
        refined = bool(state["feedback"])
        funding_bullets = []
        for recommendation in funding["recommendations"]:
            bullet = "Candidate: {} - {}".format(recommendation["name"], recommendation["focus"])
            if refined:
                bullet += " Potential fit: {} Eligibility check: {} Program info: {}".format(
                    recommendation["fit"], recommendation["eligibility"], recommendation["source"]
                )
            funding_bullets.append(bullet)
        funding_bullets.append(funding["note"])

        thesis = "Help a clearly defined customer solve a high-value problem."
        if self.chat_provider is not None:
            generated_thesis = self.chat_provider.complete(
                "You are a pitch coach. Write one clear, compelling one-sentence startup pitch thesis. "
                "Use only the supplied information; do not invent customers, results, metrics, or product capabilities.",
                "Startup domain: {}\nCustomer problem: {}\nOpportunity: {}\nFunding context: {}".format(
                    state["startup_domain"],
                    research["customer_problem"],
                    research["opportunity"],
                    ", ".join(item["name"] for item in funding["recommendations"]),
                ),
            ).strip()
            if not generated_thesis:
                raise RuntimeError("The configured model returned an empty pitch thesis.")
            thesis = generated_thesis.splitlines()[0].strip()
            if not thesis:
                raise RuntimeError("The configured model returned an empty pitch thesis.")

        outline = [
            {
                "slide": 1,
                "title": "The opportunity",
                "bullets": [
                    "{}: {}".format(state["startup_domain"], research["opportunity"]),
                    "One-sentence thesis: " + thesis,
                ],
            },
            {
                "slide": 2,
                "title": "The problem",
                "bullets": [research["customer_problem"], "Name the first customer segment and quantify the pain with founder-verified evidence."],
            },
            {
                "slide": 3,
                "title": "The solution",
                "bullets": [
                    "Show how the product changes the customer's current workflow.",
                    "Explain the differentiator and the outcome that a pilot should measure.",
                ],
            },
            {
                "slide": 4,
                "title": "Market context",
                "bullets": research["market_signals"]
                + ["Build a bottom-up market estimate from validated customer counts and spend; no market-size figures are assumed here."],
            },
            {
                "slide": 5,
                "title": "Product and evidence",
                "bullets": [
                    "Demonstrate the core user journey and what is technically or operationally distinctive.",
                    "Insert product status, pilot results, customer quotes, and evidence only when verified.",
                ],
            },
            {
                "slide": 6,
                "title": "Business model and traction",
                "bullets": [
                    "State the proposed buyer, pricing model, and expected value capture.",
                    "Add verified traction metrics; if pre-launch, show customer discovery and pilot milestones instead.",
                ],
            },
            {
                "slide": 7,
                "title": "Go-to-market",
                "bullets": [
                    "Identify the first customer segment, channel, and decision-maker.",
                    "Address the relevant sales cycle, integrations, or adoption barriers.",
                ],
            },
            {
                "slide": 8,
                "title": "Competition and defensibility",
                "bullets": [
                    "Compare direct alternatives and the status quo against the customer's top buying criteria.",
                    "Describe a defensibility hypothesis and the evidence needed to validate it.",
                ],
            },
            {
                "slide": 9,
                "title": "Funding strategy",
                "bullets": funding_bullets,
            },
            {
                "slide": 10,
                "title": "Milestones, team, and ask",
                "bullets": [
                    "Connect the team's relevant experience to the next execution milestones.",
                    "Specify the amount sought, use of funds, and milestone unlocked once founder inputs are available.",
                    "Open validation question: {}".format(research["validation_questions"][0]),
                ],
            },
        ]
        revision = state["revision"] + 1
        event = self._event(
            state,
            "pitch_coach",
            "agent_handoff",
            "Drafted a {}-slide outline using research and funding inputs{}.".format(
                len(outline), " and peer feedback" if refined else ""
            ),
            {
                "slide_count": len(outline),
                "revision": revision,
                "refined": refined,
                "llm_provider": self.chat_provider.name if self.chat_provider else None,
                "memory_retrieval": [
                    {"agent": research_context["agent"], "similarity": research_context["similarity"]},
                    {"agent": funding_context["agent"], "similarity": funding_context["similarity"]},
                ],
            },
        )
        self._write_log(event)
        return {"outline": outline, "revision": revision, "trace": state["trace"] + [event]}

    def _peer_review(self, state: WorkflowState) -> dict[str, Any]:
        funding_slide = next(slide for slide in state["outline"] if slide["title"] == "Funding strategy")
        has_fit = any("Potential fit:" in bullet for bullet in funding_slide["bullets"])
        has_eligibility = any("Eligibility check:" in bullet for bullet in funding_slide["bullets"])
        feedback = []
        if not has_fit or not has_eligibility:
            feedback.append(
                "Funding Advisor: connect each candidate route to a plausible domain fit and state what eligibility must be verified."
            )
        summary = (
            "Review found {} actionable improvement(s).".format(len(feedback))
            if feedback
            else "Review passed: funding fit and eligibility caveats are visible; no further revision requested."
        )
        event = self._event(
            state,
            "peer_review",
            "feedback",
            summary,
            {"feedback": feedback, "revision_reviewed": state["revision"]},
        )
        self._write_log(event)
        return {"feedback": feedback, "trace": state["trace"] + [event]}

    @staticmethod
    def _review_route(state: WorkflowState) -> str:
        if state["feedback"] and state["revision"] < 2:
            return "refine"
        return "finish"

    def _event(
        self,
        state: WorkflowState,
        agent: str,
        event_name: str,
        summary: str,
        details: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "timestamp": self._timestamp(),
            "session_id": state["session_id"],
            "agent": agent,
            "event": event_name,
            "summary": summary,
            "details": details,
        }

    def _write_log(self, event: dict[str, Any]) -> None:
        self.trace_path.parent.mkdir(parents=True, exist_ok=True)
        with self.trace_path.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(event, ensure_ascii=False) + "\n")

    @staticmethod
    def _timestamp() -> str:
        return datetime.now(timezone.utc).isoformat()
