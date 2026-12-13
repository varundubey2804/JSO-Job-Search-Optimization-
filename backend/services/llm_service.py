import os
import json
import logging
from typing import Optional

logger = logging.getLogger(__name__)

try:
    from groq import Groq
    GROQ_AVAILABLE = True
except ImportError:
    GROQ_AVAILABLE = False

class LLMService:
    def __init__(self):
        self.groq_key = os.getenv("GROQ_API_KEY", "")
        self.groq_model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
        self.groq_client = None

        if GROQ_AVAILABLE and self.groq_key:
            try:
                self.groq_client = Groq(api_key=self.groq_key)
                logger.info("Groq client initialized")
            except Exception as e:
                logger.error(f"Groq init error: {e}")

    def generate_completion(
        self, 
        prompt: str, 
        system_prompt: Optional[str] = None, 
        json_mode: bool = False,
        allow_cloud_processing: bool = False,
    ) -> str:
        """
        Send prompt to the configured Groq endpoint, with a local mock fallback.
        """
        if allow_cloud_processing and self.groq_client:
            try:
                return self._call_groq(prompt, system_prompt, json_mode)
            except Exception as e:
                logger.warning(f"Groq failed: {e}. Falling back to local mock.")

        return self._mock_completion(prompt, json_mode, system_prompt)

    def _call_groq(self, prompt, system_prompt, json_mode):
        messages = []
        
        # CRITICAL FIX: Groq/Llama requires explicitly mentioning JSON in the prompt
        if json_mode and system_prompt:
            system_prompt += " You must output ONLY valid JSON."
            
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
            
        messages.append({"role": "user", "content": prompt})
        
        payload = {
            "model": self.groq_model,
            "messages": messages,
            "temperature": 0.2,
        }
        
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        response = self.groq_client.chat.completions.create(**payload)
        return response.choices[0].message.content

    def _mock_completion(self, prompt: str, json_mode: bool, system_prompt: Optional[str] = None) -> str:
        logger.info("Using Mock LLM Response")

        prompt_lower = prompt.lower()
        if "extract" in prompt_lower and "skills" in prompt_lower:
            res = {
                "skills": ["Python", "TensorFlow", "Machine Learning", "Data Analysis"]
            }
        elif json_mode and "sourcing queries" in prompt.lower():
            role = "Software Engineer"
            skills = []
            for line in prompt.splitlines():
                if line.strip().startswith("Role:"):
                    role = line.split(":", 1)[1].strip()
                elif line.strip().startswith("Skills:"):
                    skills = [value.strip() for value in line.split(":", 1)[1].split(",") if value.strip()]
            skill_logic = " OR ".join(f'"{skill}"' for skill in skills)
            res = {
                "boolean_query": f'("{role}") AND ({skill_logic})',
                "xray_base": f'("{role}") {skill_logic}',
            }
        elif json_mode and (
            "boolean" in prompt.lower()
            or "boolean" in (system_prompt or "").lower()
            or "sourcing" in prompt.lower()
        ):
            res = {
                "boolean_query": '("Machine Learning Engineer" OR "AI Engineer") AND (Python OR TensorFlow)',
                "xray_query": 'site:linkedin.com/in ("Machine Learning Engineer") ("Python" OR "TensorFlow")'
            }
        else:
            res = {"result": "Mock LLM Response"}

        return json.dumps(res) if json_mode else str(res)

llm_service = LLMService()