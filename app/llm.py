import asyncio
import json
import random
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
import httpx

from app.config import get_settings

class LlmError(Exception):
    pass

@dataclass
class LlmResult:
    content: dict[str, Any]
    model: str
    tokens_in: int
    tokens_out: int

class LlmClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: float):
        self.model = model
        self.http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "X-Title": "Dellivery NDR Rescue",
            },
        )
    async def complete_json(
        self,
        *,
        system: str,
        user: str,
        schema: dict[str, Any],
        schema_name: str = "response",
        max_attempts: int = 3,
    ) -> LlmResult:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.1,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_name,
                    "strict": True,
                    "schema": schema,
                },
            },
        }
        response = await self.request(body, max_attempts)
        data = response.json()
        choice = data["choices"][0]
        message = choice["message"]
        content = json.loads(message["content"])

        usage = data.get("usage") or {}
        return LlmResult(
            content=content,
            model=data.get("model") or self.model,
            tokens_in=usage.get("prompt_tokens", 0),
            tokens_out=usage.get("completion_tokens", 0),
        )

    async def request(self, body: dict[str, Any], max_attempts: int) -> httpx.Response:
        response = None
        for attempt in range(max_attempts):
            response = await self.http.post("/chat/completions", json=body)
            if response.status_code == 429 or response.status_code >= 500:
                await asyncio.sleep(self.backoff(attempt))
                continue
            break
        response.raise_for_status()
        return response

    @staticmethod
    def backoff(attempt: int) -> float:
        return min(8.0, 0.5 * 2**attempt) + random.uniform(0, 0.25)

    async def close(self) -> None:
        await self.http.aclose()

@lru_cache
def get_llm_client() -> LlmClient:
    settings = get_settings()
    return LlmClient(
        base_url=str(settings.openrouter_base_url),
        api_key=settings.openrouter_api_key.get_secret_value(),
        model=settings.openrouter_model,
        timeout=settings.openrouter_timeout,
    )
