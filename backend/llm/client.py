import json
from typing import AsyncIterator

import httpx

from config import Settings


class OllamaClient:
    def __init__(self, settings: Settings) -> None:
        self._url = settings.ollama_url
        self._model = settings.model
        self._timeout = settings.timeout

    async def generate_stream(self, prompt: str, system: str) -> AsyncIterator[dict]:
        """Yield raw /api/generate chunks for SSE forwarding."""
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            async with client.stream(
                "POST",
                f"{self._url}/api/generate",
                json={"model": self._model, "prompt": prompt, "system": system, "stream": True},
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        yield json.loads(line)
                    except json.JSONDecodeError:
                        continue

    async def chat(self, messages: list[dict], json_schema: dict | None = None) -> str:
        """Stream /api/chat and return fully assembled content string."""
        payload: dict = {
            "model": self._model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": 0},
        }
        if json_schema is not None:
            payload["format"] = json_schema

        full = ""
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            async with client.stream("POST", f"{self._url}/api/chat", json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    full += chunk.get("message", {}).get("content", "")
                    if chunk.get("done"):
                        break
        return full

    async def complete(self, prompt: str, system: str) -> str:
        """Stream /api/generate and return fully assembled response string."""
        full = ""
        async with httpx.AsyncClient(timeout=self._timeout) as client:
            async with client.stream(
                "POST",
                f"{self._url}/api/generate",
                json={"model": self._model, "prompt": prompt, "system": system, "stream": True},
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    full += chunk.get("response", "")
                    if chunk.get("done"):
                        break
        return full
