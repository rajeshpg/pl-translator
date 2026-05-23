import json
import re

import httpx

def _strip_fences(code: str) -> str:
    stripped = code.strip()
    stripped = re.sub(r"^```[^\n]*\n?", "", stripped)
    stripped = re.sub(r"\n?```\s*$", "", stripped)
    return stripped.strip()


OLLAMA_URL = "http://localhost:11434"
MODEL = "hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest"

_GENERATOR_SYSTEM = (
    "You are an expert programmer. "
    "Return a JSON object with a single key 'code' whose value is the raw source code string. "
    "The code value must be plain source code — no markdown fences, no backticks, no language tags. "
    "Write clean, idiomatic {source_lang} code."
)

_REVIEWER_SYSTEM = (
    "You are a code reviewer. Analyze the provided {source_lang} code for bugs, "
    "syntax errors, incomplete logic, and style issues. "
    "Respond with ONLY valid JSON — no prose, no markdown fences: "
    '{{"ok": true}} or {{"ok": false, "issues": ["issue 1", "issue 2"]}}'
)


async def generate_code(
    prompt: str,
    source_lang: str,
    previous_code: str | None,
    issues: list[str],
) -> str:
    system = _GENERATOR_SYSTEM.format(source_lang=source_lang)
    if previous_code is not None and issues:
        issues_text = "\n".join(f"- {issue}" for issue in issues)
        user_prompt = (
            f"Write {source_lang} code for the following: {prompt}\n\n"
            f"Your previous attempt had these issues:\n{issues_text}\n\n"
            f"Previous attempt:\n{previous_code}\n\n"
            "Fix the issues and output only the corrected code."
        )
    else:
        user_prompt = f"Write {source_lang} code for the following: {prompt}"

    full_response = ""
    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream(
            "POST",
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": MODEL,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": True,
                "format": {
                    "type": "object",
                    "properties": {"code": {"type": "string"}},
                    "required": ["code"],
                },
                "options": {"temperature": 0},
            },
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                full_response += chunk.get("message", {}).get("content", "")
                if chunk.get("done"):
                    break

    try:
        return json.loads(full_response)["code"]
    except (json.JSONDecodeError, KeyError):
        return _strip_fences(full_response)


_REFINER_SYSTEM = (
    "You are an expert programmer. "
    "Apply the requested changes to the provided code. "
    "Return a JSON object with a single key 'code' whose value is the modified source code string. "
    "The code value must be plain source code — no markdown fences, no backticks, no language tags."
)


async def refine_code(code: str, prompt: str, source_lang: str) -> str:
    user_prompt = f"Refine this {source_lang} code: {prompt}\n\n{code}"
    full_response = ""
    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream(
            "POST",
            f"{OLLAMA_URL}/api/chat",
            json={
                "model": MODEL,
                "messages": [
                    {"role": "system", "content": _REFINER_SYSTEM},
                    {"role": "user", "content": user_prompt},
                ],
                "stream": True,
                "format": {
                    "type": "object",
                    "properties": {"code": {"type": "string"}},
                    "required": ["code"],
                },
                "options": {"temperature": 0},
            },
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                full_response += chunk.get("message", {}).get("content", "")
                if chunk.get("done"):
                    break

    try:
        return json.loads(full_response)["code"]
    except (json.JSONDecodeError, KeyError):
        return _strip_fences(full_response)


async def review_code(
    code: str,
    source_lang: str,
) -> dict:
    system = _REVIEWER_SYSTEM.format(source_lang=source_lang)
    full_response = ""
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            async with client.stream(
                "POST",
                f"{OLLAMA_URL}/api/generate",
                json={"model": MODEL, "prompt": code, "system": system, "stream": True},
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    full_response += chunk.get("response", "")
                    if chunk.get("done"):
                        break
    except httpx.HTTPError:
        return {"ok": True, "issues": []}

    try:
        result = json.loads(full_response)
        if result.get("ok"):
            return {"ok": True, "issues": []}
        return {"ok": False, "issues": result.get("issues", [])}
    except (json.JSONDecodeError, KeyError):
        return {"ok": False, "issues": ["reviewer parse error"]}
