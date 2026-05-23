import logging
from typing import AsyncIterator

import httpx

from agent import generate_code, review_code
from config import Settings

logger = logging.getLogger("pl_translator.services.generation")


class GenerationService:
    def __init__(self, llm, settings: Settings) -> None:
        self._llm = llm
        self._max_iterations = settings.max_agent_iterations

    async def generate(self, prompt: str, lang: str) -> AsyncIterator[dict]:
        logger.info("agent generate start lang=%s prompt_len=%d max_iterations=%d", lang, len(prompt), self._max_iterations)
        code = ""
        issues: list[str] = []

        for n in range(1, self._max_iterations + 1):
            try:
                prev_code = code if n > 1 else None
                code = await generate_code(self._llm, prompt, lang, prev_code, issues)
            except httpx.HTTPError as exc:
                logger.warning("agent generate http error n=%d: %s", n, exc)
                yield {"event": "error", "error": str(exc)}
                return

            if not code.strip():
                issues = ["generated empty output"]
                logger.warning("agent generate empty output n=%d lang=%s", n, lang)
                yield {"event": "iteration", "n": n, "code": code, "issues": issues}
                if n == self._max_iterations:
                    logger.warning("agent generate max iterations reached lang=%s", lang)
                    yield {"event": "done", "code": code, "iterations": n, "warnings": ["max iterations reached"]}
                continue

            result = await review_code(self._llm, code, lang)
            issues = result.get("issues", [])
            logger.debug("agent review n=%d ok=%s issues=%d code_len=%d", n, result["ok"], len(issues), len(code))
            yield {"event": "iteration", "n": n, "code": code, "issues": issues}

            if result["ok"]:
                logger.info("agent generate done lang=%s iterations=%d code_len=%d", lang, n, len(code))
                yield {"event": "done", "code": code, "iterations": n}
                return

            if n == self._max_iterations:
                logger.warning("agent generate max iterations reached lang=%s issues=%s", lang, issues)
                yield {"event": "done", "code": code, "iterations": n, "warnings": ["max iterations reached"]}
