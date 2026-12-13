from pydantic import BaseModel, Field
from typing import List

class GenerateQueryRequest(BaseModel):
    role: str
    skills: List[str] = Field(..., min_length=1)
    experience: str
    location: str
    platform: str
    consent_granted: bool = False
    consent_notice_version: str = "DPDP-2026-v1"

class GenerateQueryResponse(BaseModel):
    boolean_query: str
    xray_query: str
    search_links: List[str]
    task_id: str
    agent_status: str
    goal: str
    plan: List[str]
    tool_calls: List[dict]
    quality_score: int
    trace: List[str]

class ExtractedSkillsResponse(BaseModel):
    skills: List[str]

class QueryHistoryItem(BaseModel):
    id: str
    role: str
    platform: str
    boolean_query: str
    xray_query: str
    created_at: str

class QueryHistoryResponse(BaseModel):
    history: List[QueryHistoryItem]

class AnalyticsResponse(BaseModel):
    queries_per_day: dict
    active_users: int
    top_roles: dict
