import json
import sys

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent import refine_code
from cache import TranslationCache
from config import load_settings
from llm.client import OllamaClient

_settings = load_settings()
_cache = TranslationCache(persist=_settings.cache_backend == "disk", path=_settings.cache_dir)
_llm = OllamaClient(_settings)

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[_settings.cors_origin],
    allow_methods=["POST", "OPTIONS"],
    allow_headers=["*"],
)

SYSTEM_PROMPT = (
    "You are an expert code translator. "
    "Output ONLY the translated code with no explanation, no markdown fences, no commentary. "
    "Preserve the logic, idioms, and best practices of the target language."
)

GENERATE_SYSTEM_PROMPT = (
    "You are an expert programmer. "
    "Output ONLY the code with no explanation, no markdown fences, no commentary. "
    "Write clean, idiomatic code in the target language."
)


class TranslateRequest(BaseModel):
    source_lang: str = Field(min_length=1)
    target_lang: str = Field(min_length=1)
    code: str


class GenerateRequest(BaseModel):
    prompt: str
    source_lang: str = Field(min_length=1)


class RefineRequest(BaseModel):
    code: str
    prompt: str
    source_lang: str = Field(min_length=1)


def _log_metrics(chunk: dict, source_lang: str, target_lang: str) -> None:
    ns = 1e9
    total_ms = chunk.get("total_duration", 0) / 1e6
    load_ms = chunk.get("load_duration", 0) / 1e6
    prompt_tokens = chunk.get("prompt_eval_count", 0)
    prompt_ms = chunk.get("prompt_eval_duration", 0) / 1e6
    eval_tokens = chunk.get("eval_count", 0)
    eval_ns = chunk.get("eval_duration", 0)
    tokens_per_sec = eval_tokens / (eval_ns / ns) if eval_ns else 0
    print(
        f"ollama_metrics source={source_lang} target={target_lang} total_ms={total_ms:.0f} "
        f"load_ms={load_ms:.0f} prompt_tokens={prompt_tokens} prompt_ms={prompt_ms:.0f} "
        f"gen_tokens={eval_tokens} tokens_per_sec={tokens_per_sec:.1f}",
        file=sys.stderr,
        flush=True,
    )


@app.post("/generate")
async def generate(request: GenerateRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    prompt = f"Write {request.source_lang} code for the following: {request.prompt}"

    async def _stream():
        try:
            async for chunk in _llm.generate_stream(prompt, GENERATE_SYSTEM_PROMPT):
                yield f"data: {json.dumps(chunk)}\n\n"
                if chunk.get("done"):
                    _log_metrics(chunk, request.source_lang, "generate")
        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


@app.post("/agent/generate")
async def agent_generate(request: GenerateRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    from agent import generate_code, review_code

    async def _stream():
        code = ""
        issues: list[str] = []
        for n in range(1, _settings.max_agent_iterations + 1):
            try:
                prev_code = code if n > 1 else None
                code = await generate_code(_llm, request.prompt, request.source_lang, prev_code, issues)
            except httpx.HTTPError as exc:
                yield f"data: {json.dumps({'event': 'error', 'error': str(exc)})}\n\n"
                return

            if not code.strip():
                issues = ["generated empty output"]
                yield f"data: {json.dumps({'event': 'iteration', 'n': n, 'code': code, 'issues': issues})}\n\n"
                if n == _settings.max_agent_iterations:
                    yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': n, 'warnings': ['max iterations reached']})}\n\n"
                continue

            result = await review_code(_llm, code, request.source_lang)
            issues = result.get("issues", [])
            yield f"data: {json.dumps({'event': 'iteration', 'n': n, 'code': code, 'issues': issues})}\n\n"

            if result["ok"]:
                yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': n})}\n\n"
                return

            if n == _settings.max_agent_iterations:
                yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': n, 'warnings': ['max iterations reached']})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


@app.post("/refine")
async def refine(request: RefineRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="code must not be empty")
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    async def _stream():
        try:
            code = await refine_code(_llm, request.code, request.prompt, request.source_lang)
        except httpx.HTTPError as exc:
            yield f"data: {json.dumps({'event': 'error', 'error': str(exc)})}\n\n"
            return
        yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': 1})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


@app.post("/translate")
async def translate(request: TranslateRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="code must not be empty")

    if request.source_lang == request.target_lang:
        async def _same():
            yield f"data: {json.dumps({'response': request.code, 'done': True})}\n\n"
        return StreamingResponse(_same(), media_type="text/event-stream")

    hit = _cache.get(request.source_lang, request.target_lang, request.code)
    if hit:
        async def _cached():
            yield f"data: {json.dumps({'response': hit, 'cached': True, 'done': True})}\n\n"
        return StreamingResponse(_cached(), media_type="text/event-stream")

    prompt = (
        f"Translate the following {request.source_lang} code to {request.target_lang}.\n\n"
        f"{request.code}"
    )

    async def _stream():
        full_response: list[str] = []
        try:
            async for chunk in _llm.generate_stream(prompt, SYSTEM_PROMPT):
                yield f"data: {json.dumps(chunk)}\n\n"
                if chunk.get("response"):
                    full_response.append(chunk["response"])
                if chunk.get("done"):
                    _log_metrics(chunk, request.source_lang, request.target_lang)
                    result = "".join(full_response)
                    if result:
                        _cache.set(request.source_lang, request.target_lang, request.code, result)
        except Exception as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")
