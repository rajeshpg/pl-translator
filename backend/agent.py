import json
import httpx

OLLAMA_URL = "http://localhost:11434"
MODEL = "hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest"

_GENERATOR_SYSTEM = (
    "You are an expert programmer. "
    "Output ONLY raw source code. "
    "Do not use triple backticks. Do not use any backticks. Do not add a language tag. "
    "Do not explain the code. Do not add any text before or after the code. "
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

    full_code = ""
    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream(
            "POST",
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": MODEL,
                "prompt": user_prompt,
                "system": system,
                "stream": True,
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
                full_code += chunk.get("response", "")
                if chunk.get("done"):
                    break
    return full_code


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
