from .skill_extractor import skill_extractor
from .query_generator import query_generator
from .platform_adapter import platform_adapter
import logging
from typing import Any, Literal, TypedDict

from langgraph.graph import END, StateGraph

logger = logging.getLogger(__name__)


class QueryAgentState(TypedDict, total=False):
    role: str
    skills: list[str]
    experience: str
    location: str
    platform: str
    enhanced_skills: list[str]
    base_queries: dict[str, str]
    final_queries: dict[str, Any]
    validation_errors: list[str]
    retry_count: int
    trace: list[str]
    allow_cloud_processing: bool


class ResumeAgentState(TypedDict, total=False):
    resume_text: str
    skills: list[str]
    validation_errors: list[str]
    retry_count: int
    trace: list[str]
    allow_cloud_processing: bool


class JobAgentOrchestrator:
    """LangGraph orchestrator with bounded validation and feedback loops."""

    MAX_RETRIES = 2

    def __init__(self):
        self.skill_extractor = skill_extractor
        self.query_generator = query_generator
        self.platform_adapter = platform_adapter
        self.query_graph = self._build_query_graph()
        self.resume_graph = self._build_resume_graph()

    def _normalize_skills(self, state: QueryAgentState) -> QueryAgentState:
        normalized = []
        for skill in state.get("skills", []):
            value = " ".join(skill.strip().split())
            if value and value.lower() not in {item.lower() for item in normalized}:
                normalized.append(value)
        trace = state.get("trace", [])
        trace.append(f"normalized {len(normalized)} unique skills")
        return {
            **state,
            "enhanced_skills": normalized,
            "retry_count": state.get("retry_count", 0),
            "trace": trace,
        }

    def _generate_queries(self, state: QueryAgentState) -> QueryAgentState:
        base_queries = self.query_generator.generate_base_queries(
            role=state["role"],
            skills=state["enhanced_skills"],
            experience=state["experience"],
            location=state["location"],
            allow_cloud_processing=state.get("allow_cloud_processing", False),
        )
        trace = state.get("trace", [])
        trace.append("generated base Boolean and X-Ray queries")
        return {**state, "base_queries": base_queries, "trace": trace}

    def _validate_queries(self, state: QueryAgentState) -> QueryAgentState:
        base_queries = state.get("base_queries", {})
        errors = []
        if not state.get("enhanced_skills"):
            errors.append("skills are missing")
        if not isinstance(base_queries.get("boolean_query"), str) or not base_queries["boolean_query"].strip():
            errors.append("boolean_query is missing")
        if not isinstance(base_queries.get("xray_base"), str) or not base_queries["xray_base"].strip():
            errors.append("xray_base is missing")

        trace = state.get("trace", [])
        if errors:
            retry_count = state.get("retry_count", 0) + 1
            trace.append(f"validation failed: {', '.join(errors)} (retry {retry_count})")
            state["retry_count"] = retry_count
        else:
            trace.append("query validation passed")
        return {**state, "validation_errors": errors, "trace": trace}

    def _route_validation(self, state: QueryAgentState) -> Literal["generate", "adapt", "fallback"]:
        if not state.get("validation_errors"):
            return "adapt"
        if state.get("retry_count", 0) <= self.MAX_RETRIES:
            return "generate"
        return "fallback"

    def _fallback_queries(self, state: QueryAgentState) -> QueryAgentState:
        role = state["role"]
        skills = state["enhanced_skills"]
        skill_logic = " OR ".join(f'"{skill}"' for skill in skills)
        fallback = {
            "boolean_query": f'("{role}") AND ({skill_logic})',
            "xray_base": f'("{role}") {skill_logic}',
        }
        trace = state.get("trace", [])
        trace.append("used deterministic fallback after retry limit")
        return {**state, "base_queries": fallback, "validation_errors": [], "trace": trace}

    def _adapt_platform(self, state: QueryAgentState) -> QueryAgentState:
        final_queries = self.platform_adapter.adapt_queries(
            base_queries=state["base_queries"],
            platform=state["platform"],
            location=state["location"],
        )
        trace = state.get("trace", [])
        trace.append(f"adapted queries for {state['platform']}")
        return {**state, "final_queries": final_queries, "trace": trace}

    def _build_query_graph(self):
        graph = StateGraph(QueryAgentState)
        graph.add_node("normalize_skills", self._normalize_skills)
        graph.add_node("generate_queries", self._generate_queries)
        graph.add_node("validate_queries", self._validate_queries)
        graph.add_node("fallback_queries", self._fallback_queries)
        graph.add_node("adapt_platform", self._adapt_platform)
        graph.set_entry_point("normalize_skills")
        graph.add_edge("normalize_skills", "generate_queries")
        graph.add_edge("generate_queries", "validate_queries")
        graph.add_conditional_edges(
            "validate_queries",
            self._route_validation,
            {
                "generate": "generate_queries",
                "adapt": "adapt_platform",
                "fallback": "fallback_queries",
            },
        )
        graph.add_edge("fallback_queries", "adapt_platform")
        graph.add_edge("adapt_platform", END)
        return graph.compile()

    def _extract_resume_skills(self, state: ResumeAgentState) -> ResumeAgentState:
        skills = self.skill_extractor.extract_from_text(
            state["resume_text"],
            allow_cloud_processing=state.get("allow_cloud_processing", False),
        )
        trace = state.get("trace", [])
        trace.append(f"resume extractor found {len(skills)} skills")
        return {**state, "skills": skills, "validation_errors": [], "trace": trace}

    def _validate_resume_skills(self, state: ResumeAgentState) -> ResumeAgentState:
        skills = state.get("skills", [])
        errors = []
        if not isinstance(skills, list) or not skills:
            errors.append("skills are missing")
        trace = state.get("trace", [])
        if errors:
            retry_count = state.get("retry_count", 0) + 1
            trace.append(f"resume validation failed (retry {retry_count})")
            state["retry_count"] = retry_count
        else:
            trace.append("resume skill validation passed")
        return {**state, "validation_errors": errors, "trace": trace}

    def _route_resume_validation(self, state: ResumeAgentState) -> Literal["extract", "finish"]:
        if not state.get("validation_errors"):
            return "finish"
        if state.get("retry_count", 0) <= self.MAX_RETRIES:
            return "extract"
        return "finish"

    def _build_resume_graph(self):
        graph = StateGraph(ResumeAgentState)
        graph.add_node("extract_skills", self._extract_resume_skills)
        graph.add_node("validate_skills", self._validate_resume_skills)
        graph.set_entry_point("extract_skills")
        graph.add_edge("extract_skills", "validate_skills")
        graph.add_conditional_edges(
            "validate_skills",
            self._route_resume_validation,
            {"extract": "extract_skills", "finish": END},
        )
        return graph.compile()

    def process_job_search_request(
        self,
        role: str,
        skills: list[str],
        experience: str,
        location: str,
        platform: str,
        allow_cloud_processing: bool = False,
    ) -> dict:
        logger.info("Starting job search agent")
        result = self.query_graph.invoke({
            "role": role.strip(),
            "skills": skills,
            "experience": experience.strip(),
            "location": location.strip(),
            "platform": platform,
            "allow_cloud_processing": allow_cloud_processing,
            "retry_count": 0,
            "trace": [],
        })
        logger.info("Agent trace: %s", " -> ".join(result["trace"]))
        return result["final_queries"]

    def extract_skills_from_resume(
        self,
        text: str,
        allow_cloud_processing: bool = False,
    ) -> list[str]:
        logger.info("Extracting skills from resume")
        result = self.resume_graph.invoke({
            "resume_text": text,
            "allow_cloud_processing": allow_cloud_processing,
            "retry_count": 0,
            "trace": [],
        })
        logger.info("Agent trace: %s", " -> ".join(result["trace"]))
        return result.get("skills", [])

job_agent = JobAgentOrchestrator()
