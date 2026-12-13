from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from ..models.schemas import (
    GenerateQueryRequest, GenerateQueryResponse, 
    ExtractedSkillsResponse, QueryHistoryResponse, 
    AnalyticsResponse
)
from .auth import verify_token, require_role
from ..agent.job_agent import job_agent
import logging
import uuid
import os
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)
router = APIRouter()

# In-memory prototype data; replace with an application database only when persistence is required.
mock_query_history = []
MAX_HISTORY_ITEMS_PER_USER = int(os.getenv("MAX_HISTORY_ITEMS_PER_USER", "20"))
HISTORY_RETENTION_MINUTES = int(os.getenv("HISTORY_RETENTION_MINUTES", "15"))
MAX_RESUME_BYTES = int(os.getenv("MAX_RESUME_BYTES", "100000"))


def purge_expired_history():
    cutoff = datetime.now() - timedelta(minutes=HISTORY_RETENTION_MINUTES)
    mock_query_history[:] = [
        item for item in mock_query_history
        if datetime.fromisoformat(item["created_at"]) >= cutoff
    ]


def validate_consent(request) -> bool:
    return request.consent_granted and request.consent_notice_version == "DPDP-2026-v1"

@router.post("/generate-query", response_model=GenerateQueryResponse)
async def generate_query(request: GenerateQueryRequest, user: dict = Depends(verify_token)):
    if not validate_consent(request):
        raise HTTPException(
            status_code=428,
            detail="Consent is required for the stated job-search processing purpose.",
        )

    purge_expired_history()
    logger.info("Authorized user requested query generation")
    
    try:
        result = job_agent.process_job_search_request(
            role=request.role,
            skills=request.skills,
            experience=request.experience,
            location=request.location,
            platform=request.platform,
            allow_cloud_processing=request.consent_granted,
        )
        
        # Save to mock history
        history_item = {
            "id": str(uuid.uuid4()),
            "user_id": user["user_id"],
            "role": request.role,
            "platform": request.platform,
            "boolean_query": result["boolean_query"],
            "xray_query": result["xray_query"],
            "created_at": datetime.now().isoformat()
        }
        mock_query_history.append(history_item)
        user_items = [
            item for item in mock_query_history
            if item["user_id"] == user["user_id"]
        ]
        if len(user_items) > MAX_HISTORY_ITEMS_PER_USER:
            excess = len(user_items) - MAX_HISTORY_ITEMS_PER_USER
            ids_to_remove = {item["id"] for item in user_items[:excess]}
            mock_query_history[:] = [
                item for item in mock_query_history
                if item["id"] not in ids_to_remove
            ]
        
        return GenerateQueryResponse(**result)
    except Exception as e:
        logger.error(f"Error generating query: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate query")


@router.post("/extract-skills", response_model=ExtractedSkillsResponse)
async def extract_skills(
    file: UploadFile = File(...),
    consent_granted: bool = Form(False),
    consent_notice_version: str = Form(""),
    user: dict = Depends(require_role(["HR Consultant", "Admin"])),
):
    if not consent_granted or consent_notice_version != "DPDP-2026-v1":
        raise HTTPException(
            status_code=428,
            detail="Explicit consent is required before resume processing.",
        )
    if file.content_type not in {"text/plain", "application/octet-stream"}:
        raise HTTPException(status_code=415, detail="Only plain-text resumes are accepted.")

    logger.info("Authorized HR or Admin user submitted a resume for skill extraction")
    try:
        content = await file.read()
        if len(content) > MAX_RESUME_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"Resume exceeds the {MAX_RESUME_BYTES}-byte processing limit.",
            )
        text_content = content.decode("utf-8", errors="strict")
        text_content = text_content[:20000]
        skills = job_agent.extract_skills_from_resume(
            text_content,
            allow_cloud_processing=True,
        )
        return ExtractedSkillsResponse(skills=skills)
    except UnicodeDecodeError:
        raise HTTPException(status_code=415, detail="Resume must be UTF-8 plain text.")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error extracting skills: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to extract skills: {str(e)}")


@router.get("/query-history", response_model=QueryHistoryResponse)
async def query_history(user: dict = Depends(verify_token)):
    purge_expired_history()
    logger.info("Authorized user requested query history")
    # Filter for user (unless Admin)
    if user["role"] == "Admin":
        history = mock_query_history
    else:
        history = [h for h in mock_query_history if h["user_id"] == user["user_id"]]
    
    return QueryHistoryResponse(history=history)


@router.delete("/privacy/data")
async def delete_personal_data(user: dict = Depends(verify_token)):
    purge_expired_history()
    before = len(mock_query_history)
    mock_query_history[:] = [
        item for item in mock_query_history
        if item["user_id"] != user["user_id"]
    ]
    return {
        "status": "deleted",
        "deleted_items": before - len(mock_query_history),
    }


@router.get("/agent/tasks/{task_id}")
async def get_agent_task(task_id: str, user: dict = Depends(verify_token)):
    task = job_agent.task_store.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Agent task not found")
    return task


@router.get("/analytics", response_model=AnalyticsResponse)
async def get_analytics(user: dict = Depends(require_role(["Admin", "Licensing Manager"]))):
    logger.info(f"User {user['user_id']} requesting analytics")
    
    # Mock Analytics Data
    return AnalyticsResponse(
        queries_per_day={"2023-10-24": 150, "2023-10-25": 200, "2023-10-26": 320},
        active_users=1050,
        top_roles={"Machine Learning Engineer": 500, "Data Scientist": 450, "Software Engineer": 400}
    )
