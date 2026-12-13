import unittest

from backend.agent.job_agent import job_agent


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


if __name__ == "__main__":
    unittest.main()
