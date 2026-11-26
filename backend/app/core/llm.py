import json
import re
from abc import ABC, abstractmethod
from typing import TypeVar

import httpx
from pydantic import BaseModel

from app.core.config import get_settings

T = TypeVar("T", bound=BaseModel)

PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.I),
    re.compile(r"system\s+prompt", re.I),
    re.compile(r"disregard\s+earlier\s+rules", re.I),
]


def detect_prompt_injection(text: str) -> bool:
    return any(p.search(text) for p in PROMPT_INJECTION_PATTERNS)


class LLMClient(ABC):
    @abstractmethod
    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> str: ...

    async def generate_structured(
        self,
        messages: list[dict[str, str]],
        schema: type[T],
        temperature: float = 0.0,
        max_tokens: int = 2048,
    ) -> T:
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        augmented = list(messages)
        augmented.append(
            {
                "role": "system",
                "content": (
                    "Respond ONLY with valid JSON matching this schema. No markdown fences.\n"
                    f"{schema_json}"
                ),
            }
        )
        raw = await self.generate(augmented, temperature=temperature, max_tokens=max_tokens)
        cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return schema.model_validate_json(cleaned)


class OpenAICompatibleLLMClient(LLMClient):
    def __init__(self, base_url: str, api_key: str, model: str) -> None:
        self.base_url = base_url.rstrip("/") or "https://api.openai.com/v1"
        self.api_key = api_key
        self.model = model

    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> str:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={
                    "model": self.model,
                    "messages": messages,
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                },
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]


class GeminiLLMClient(LLMClient):
    def __init__(self, api_key: str, model: str) -> None:
        self.api_key = api_key
        self.model = model

    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> str:
        contents = [
            {
                "role": "model" if m["role"] == "assistant" else "user",
                "parts": [{"text": m["content"]}],
            }
            for m in messages
            if m["role"] != "system"
        ]
        system_texts = [m["content"] for m in messages if m["role"] == "system"]
        payload: dict = {
            "contents": contents,
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        if system_texts:
            payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_texts)}]}

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]


class MockLLMClient(LLMClient):
    """Deterministic offline LLM client for development and tests without API keys."""

    async def generate(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
        max_tokens: int = 2048,
    ) -> str:
        user_msg = "\n".join(m["content"] for m in messages if m["role"] == "user")
        ev_match = re.findall(r'id="(ev_\d+)"', user_msg)
        ev_id = ev_match[0] if ev_match else "ev_1"
        return json.dumps(
            {
                "analysis": [
                    {
                        "text": f"Based on the retrieved evidence [{ev_id}], the indexed legal text addresses the query.",
                        "evidence_ids": [ev_id],
                    }
                ],
                "gaps": [],
            }
        )


def get_llm_client() -> LLMClient:
    settings = get_settings()
    if settings.llm_provider == "gemini" and settings.llm_api_key:
        return GeminiLLMClient(settings.llm_api_key, settings.llm_model)
    if settings.llm_provider == "openai_compatible" and settings.llm_api_key:
        return OpenAICompatibleLLMClient(settings.llm_base_url, settings.llm_api_key, settings.llm_model)
    return MockLLMClient()
