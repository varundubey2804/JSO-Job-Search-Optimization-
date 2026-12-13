import unittest
from fastapi.testclient import TestClient

from backend.agent.job_agent import job_agent
from backend.app import app


class LangGraphAgentTests(unittest.TestCase):
    def test_query_graph_generates_platform_output(self):
        result = job_agent.process_job_search_request(
            role="AI Engineer",
            skills=["Python", " python ", "FastAPI"],
            experience="2 years",
            location="Remote",
            platform="LinkedIn",
        )

        self.assertIn("AI Engineer", result["boolean_query"])
        self.assertIn("Python", result["boolean_query"])
        self.assertIn("FastAPI", result["boolean_query"])
        self.assertTrue(result["xray_query"].startswith("site:linkedin.com/in"))
        self.assertEqual(len(result["search_links"]), 2)
        self.assertEqual(result["agent_status"], "completed")
        self.assertIn("query_quality", [call["tool"] for call in result["tool_calls"]])
        self.assertIn("platform_availability", [call["tool"] for call in result["tool_calls"]])
        self.assertGreaterEqual(result["quality_score"], 70)

    def test_query_graph_deduplicates_skills(self):
        result = job_agent.query_graph.invoke({
            "role": "Backend Engineer",
            "skills": ["Python", "Python", "FastAPI"],
            "experience": "3 years",
            "location": "Bangalore",
            "platform": "LinkedIn",
            "retry_count": 0,
            "trace": [],
        })

        boolean_query = result["final_queries"]["boolean_query"]
        self.assertEqual(boolean_query.lower().count("python"), 1)

    def test_resume_graph_extracts_skills_without_external_api(self):
        skills = job_agent.extract_skills_from_resume(
            "Python TensorFlow Machine Learning"
        )

        self.assertIn("Python", skills)
        self.assertIn("TensorFlow", skills)


class PrivacyControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_generate_query_requires_explicit_consent(self):
        response = self.client.post(
            "/api/generate-query",
            headers={"Authorization": "Bearer mock-user-token"},
            json={
                "role": "AI Engineer",
                "skills": ["Python"],
                "experience": "2 years",
                "location": "Remote",
                "platform": "LinkedIn",
                "consent_granted": False,
                "consent_notice_version": "DPDP-2026-v1",
            },
        )
        self.assertEqual(response.status_code, 428)

    def test_generate_query_accepts_valid_consent(self):
        response = self.client.post(
            "/api/generate-query",
            headers={"Authorization": "Bearer mock-user-token"},
            json={
                "role": "AI Engineer",
                "skills": ["Python"],
                "experience": "2 years",
                "location": "Remote",
                "platform": "LinkedIn",
                "consent_granted": True,
                "consent_notice_version": "DPDP-2026-v1",
            },
        )
        self.assertEqual(response.status_code, 200)

    def test_user_can_delete_retained_history(self):
        response = self.client.delete(
            "/api/privacy/data",
            headers={"Authorization": "Bearer mock-user-token"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "deleted")

    def test_resume_extraction_requires_explicit_consent(self):
        response = self.client.post(
            "/api/extract-skills",
            headers={"Authorization": "Bearer mock-hr-token"},
            files={"file": ("resume.txt", b"Python TensorFlow", "text/plain")},
            data={
                "consent_granted": "false",
                "consent_notice_version": "DPDP-2026-v1",
            },
        )
        self.assertEqual(response.status_code, 428)


if __name__ == "__main__":
    unittest.main()
