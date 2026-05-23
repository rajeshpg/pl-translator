from typing import AsyncIterator

import httpx

from agent import generate_code, review_code
from config import Settings


class GenerationService:
    def __init__(self, llm, settings: Settings) -> None:
        self._llm = llm
        self._max_iterations = settings.max_agent_iterations

    async def generate(self, prompt: str, lang: str) -> AsyncIterator[dict]:
        code = ""
        issues: list[str] = []

        for n in range(1, self._max_iterations + 1):
            try:
                prev_code = code if n > 1 else None
                code = await generate_code(self._llm, prompt, lang, prev_code, issues)
            except httpx.HTTPError as exc:
                yield {"event": "error", "error": str(exc)}
                return

            if not code.strip():
                issues = ["generated empty output"]
                yield {"event": "iteration", "n": n, "code": code, "issues": issues}
                if n == self._max_iterations:
                    yield {"event": "done", "code": code, "iterations": n, "warnings": ["max iterations reached"]}
                continue

            result = await review_code(self._llm, code, lang)
            issues = result.get("issues", [])
            yield {"event": "iteration", "n": n, "code": code, "issues": issues}

            if result["ok"]:
                yield {"event": "done", "code": code, "iterations": n}
                return

            if n == self._max_iterations:
                yield {"event": "done", "code": code, "iterations": n, "warnings": ["max iterations reached"]}
