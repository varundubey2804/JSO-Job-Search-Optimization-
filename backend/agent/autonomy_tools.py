import urllib.parse
from typing import Any

import httpx


class ToolResult:
    def __init__(self, name: str, status: str, details: dict[str, Any]):
        self.name = name
        self.status = status
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.name,
            "status": self.status,
            "details": self.details,
        }


class QueryQualityTool:
    name = "query_quality"

    def run(self, role: str, skills: list[str], base_queries: dict[str, str]) -> ToolResult:
        boolean_query = base_queries.get("boolean_query", "")
        xray_base = base_queries.get("xray_base", "")
        score = 0
        if role.lower() in boolean_query.lower():
            score += 30
        matched_skills = sum(1 for skill in skills if skill.lower() in boolean_query.lower())
        if skills:
            score += round(40 * matched_skills / len(skills))
        if " AND " in boolean_query:
            score += 15
        if " OR " in boolean_query:
            score += 15
        if not xray_base.strip():
            score -= 20
        score = max(0, min(100, score))
        return ToolResult(
            self.name,
            "passed" if score >= 70 else "needs_revision",
            {"quality_score": score, "matched_skills": matched_skills},
        )


class PlatformAvailabilityTool:
    name = "platform_availability"

    HOMEPAGES = {
        "LinkedIn": "https://www.linkedin.com",
        "Indeed": "https://www.indeed.com",
        "Naukri": "https://www.naukri.com",
        "Glassdoor": "https://www.glassdoor.com",
        "Reed": "https://www.reed.co.uk",
        "TotalJobs": "https://www.totaljobs.com",
    }

    def run(self, platform: str) -> ToolResult:
        url = self.HOMEPAGES.get(platform)
        if not url:
            return ToolResult(self.name, "unavailable", {"reason": "unknown platform"})
        try:
            with httpx.Client(timeout=5.0, follow_redirects=True) as client:
                response = client.get(url, headers={"User-Agent": "JSO-Agent/1.0"})
            return ToolResult(
                self.name,
                "available" if response.status_code < 500 else "degraded",
                {
                    "platform": platform,
                    "status_code": response.status_code,
                    "probe": url,
                },
            )
        except httpx.HTTPError as error:
            return ToolResult(
                self.name,
                "degraded",
                {"platform": platform, "reason": type(error).__name__},
            )


class SkillNormalizationTool:
    name = "skill_normalization"

    def run(self, skills: list[str]) -> ToolResult:
        normalized = []
        for skill in skills:
            value = " ".join(skill.strip().split())
            if value and value.lower() not in {item.lower() for item in normalized}:
                normalized.append(value)
        return ToolResult(
            self.name,
            "passed" if normalized else "needs_revision",
            {"skills": normalized, "count": len(normalized)},
        )


class SearchLinkTool:
    name = "search_link_builder"

    def run(self, query: str, platform_url: str) -> ToolResult:
        encoded = urllib.parse.quote(query)
        return ToolResult(
            self.name,
            "passed",
            {"search_url": f"{platform_url}{encoded}"},
        )
