from .skill_extractor import skill_extractor
from .query_generator import query_generator
from .platform_adapter import platform_adapter
import logging
from typing import Any, Literal, TypedDict
import uuid
from datetime import datetime, timezone

from langgraph.graph import END, StateGraph
from .autonomy_tools import (
    PlatformAvailabilityTool,
    QueryQualityTool,
    SkillNormalizationTool,
)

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
    goal: str
    plan: list[str]
    tool_calls: list[dict[str, Any]]
    quality_score: int
    completed: bool
    task_id: str
    started_at: str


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
        self.skill_tool = SkillNormalizationTool()
        self.quality_tool = QueryQualityTool()
        self.platform_tool = PlatformAvailabilityTool()
        self.task_store: dict[str, dict[str, Any]] = {}

    def _plan_work(self, state: QueryAgentState) -> QueryAgentState:
        plan = [
            "normalize and deduplicate candidate skills",
            "generate a Boolean and X-Ray query",
            "validate output and evaluate query quality",
        ]
        if state.get("allow_cloud_processing"):
            plan.insert(1, "use approved cloud LLM for generation")
        plan.extend([
            "probe target platform availability",
            "adapt the query and build safe search links",
        ])
        trace = state.get("trace", [])
        trace.append("planner created a goal-based execution plan")
        return {
            **state,
            "goal": f"Create a high-quality {state['platform']} search query",
            "plan": plan,
            "trace": trace,
            "completed": False,
        }

    def _run_skill_tool(self, state: QueryAgentState) -> QueryAgentState:
        result = self.skill_tool.run(state.get("skills", []))
        tool_calls = state.get("tool_calls", [])
        tool_calls.append(result.to_dict())
        normalized = result.details["skills"]
        trace = state.get("trace", [])
        trace.append(f"skill tool {result.status}: {len(normalized)} skills")
        return {
            **state,
            "enhanced_skills": normalized,
            "tool_calls": tool_calls,
            "trace": trace,
        }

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

    def _evaluate_and_probe(self, state: QueryAgentState) -> QueryAgentState:
        quality = self.quality_tool.run(
            role=state["role"],
            skills=state["enhanced_skills"],
            base_queries=state["base_queries"],
        )
        availability = self.platform_tool.run(state["platform"])
        tool_calls = state.get("tool_calls", [])
        tool_calls.extend([quality.to_dict(), availability.to_dict()])
        trace = state.get("trace", [])
        trace.append(
            f"quality tool score {quality.details['quality_score']}: {quality.status}"
        )
        trace.append(
            f"platform probe {availability.status}: HTTP "
            f"{availability.details.get('status_code', 'N/A')}"
        )
        return {
            **state,
            "quality_score": quality.details["quality_score"],
            "tool_calls": tool_calls,
            "trace": trace,
        }

    def _route_evaluation(
        self,
        state: QueryAgentState,
    ) -> Literal["generate", "adapt"]:
        if state.get("quality_score", 0) >= 70:
            return "adapt"
        retry_count = state.get("retry_count", 0)
        if retry_count >= self.MAX_RETRIES:
            return "adapt"
        retry_count += 1
        state["retry_count"] = retry_count
        state["trace"].append(
            f"autonomous controller requested query revision {retry_count}"
        )
        return "generate"

    def _complete_task(self, state: QueryAgentState) -> QueryAgentState:
        task_id = state.get("task_id") or str(uuid.uuid4())
        started_at = state.get("started_at") or datetime.now(timezone.utc).isoformat()
        completed = {
            **state,
            "task_id": task_id,
            "completed": True,
            "trace": state.get("trace", []) + ["agent completed the goal"],
            "started_at": started_at,
        }
        self.task_store[task_id] = {
            "task_id": task_id,
            "goal": completed["goal"],
            "plan": completed["plan"],
            "status": "completed",
            "quality_score": completed["quality_score"],
            "tool_calls": completed["tool_calls"],
            "trace": completed["trace"],
            "started_at": completed["started_at"],
            "completed_at": datetime.now(timezone.utc).isoformat(),
        }
        return completed

    def _build_query_graph(self):
        graph = StateGraph(QueryAgentState)
        graph.add_node("plan_work", self._plan_work)
        graph.add_node("run_skill_tool", self._run_skill_tool)
        graph.add_node("generate_queries", self._generate_queries)
        graph.add_node("validate_queries", self._validate_queries)
        graph.add_node("fallback_queries", self._fallback_queries)
        graph.add_node("evaluate_and_probe", self._evaluate_and_probe)
        graph.add_node("adapt_platform", self._adapt_platform)
        graph.add_node("complete_task", self._complete_task)
        graph.set_entry_point("plan_work")
        graph.add_edge("plan_work", "run_skill_tool")
        graph.add_edge("run_skill_tool", "generate_queries")
        graph.add_edge("generate_queries", "validate_queries")
        graph.add_conditional_edges(
            "validate_queries",
            self._route_validation,
            {
                "generate": "generate_queries",
                "adapt": "evaluate_and_probe",
                "fallback": "fallback_queries",
            },
        )
        graph.add_edge("fallback_queries", "evaluate_and_probe")
        graph.add_conditional_edges(
            "evaluate_and_probe",
            self._route_evaluation,
            {
                "generate": "generate_queries",
                "adapt": "adapt_platform",
            },
        )
        graph.add_edge("adapt_platform", "complete_task")
        graph.add_edge("complete_task", END)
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
        task_id = str(uuid.uuid4())
        result = self.query_graph.invoke({
            "role": role.strip(),
            "skills": skills,
            "experience": experience.strip(),
            "location": location.strip(),
            "platform": platform,
            "allow_cloud_processing": allow_cloud_processing,
            "retry_count": 0,
            "trace": [],
            "tool_calls": [],
            "quality_score": 0,
            "task_id": task_id,
            "started_at": datetime.now(timezone.utc).isoformat(),
        })
        logger.info("Agent trace: %s", " -> ".join(result["trace"]))
        return {
            **result["final_queries"],
            "task_id": result["task_id"],
            "agent_status": "completed",
            "goal": result["goal"],
            "plan": result["plan"],
            "tool_calls": result["tool_calls"],
            "quality_score": result["quality_score"],
            "trace": result["trace"],
        }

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
