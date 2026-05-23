import json
import sys
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import httpx

from agent import generate_code, review_code, refine_code
from cache import TranslationCache
from config import load_settings

_settings = load_settings()

_cache = TranslationCache(
    persist=_settings.cache_backend == "disk",
    path=_settings.cache_dir,
)

OLLAMA_URL = _settings.ollama_url
MODEL = _settings.model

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

    async def stream_from_ollama():
        try:
            async with httpx.AsyncClient(timeout=_settings.timeout) as client:
                async with client.stream(
                    "POST",
                    f"{OLLAMA_URL}/api/generate",
                    json={"model": MODEL, "prompt": prompt, "system": GENERATE_SYSTEM_PROMPT, "stream": True},
                ) as response:
                    if response.status_code != 200:
                        yield f"data: {json.dumps({'error': f'Ollama error: {response.status_code}'})}\n\n"
                        return
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        yield f"data: {line}\n\n"
                        try:
                            chunk = json.loads(line)
                            if chunk.get("done"):
                                _log_metrics(chunk, request.source_lang, "generate")
                        except json.JSONDecodeError:
                            pass
        except httpx.HTTPError as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(stream_from_ollama(), media_type="text/event-stream")


@app.post("/agent/generate")
async def agent_generate(request: GenerateRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    async def _stream():
        code = ""
        issues: list[str] = []

        for n in range(1, _settings.max_agent_iterations + 1):
            try:
                prev_code = code if n > 1 else None
                code = await generate_code(request.prompt, request.source_lang, prev_code, issues)
            except httpx.HTTPError as exc:
                yield f"data: {json.dumps({'event': 'error', 'error': str(exc)})}\n\n"
                return

            if not code.strip():
                issues = ["generated empty output"]
                yield f"data: {json.dumps({'event': 'iteration', 'n': n, 'code': code, 'issues': issues})}\n\n"
                if n == _settings.max_agent_iterations:
                    yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': n, 'warnings': ['max iterations reached']})}\n\n"
                continue

            result = await review_code(code, request.source_lang)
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
            code = await refine_code(request.code, request.prompt, request.source_lang)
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
        async def same_lang():
            yield f"data: {json.dumps({'response': request.code, 'done': True})}\n\n"
        return StreamingResponse(same_lang(), media_type="text/event-stream")

    hit = _cache.get(request.source_lang, request.target_lang, request.code)
    if hit:
        async def cached_response():
            yield f"data: {json.dumps({'response': hit, 'cached': True, 'done': True})}\n\n"
        return StreamingResponse(cached_response(), media_type="text/event-stream")

    prompt = (
        f"Translate the following {request.source_lang} code to {request.target_lang}.\n\n"
        f"{request.code}"
    )

    async def stream_from_ollama():
        full_response: list[str] = []
        try:
            async with httpx.AsyncClient(timeout=_settings.timeout) as client:
                async with client.stream(
                    "POST",
                    f"{OLLAMA_URL}/api/generate",
                    json={"model": MODEL, "prompt": prompt, "system": SYSTEM_PROMPT, "stream": True},
                ) as response:
                    if response.status_code != 200:
                        yield f"data: {json.dumps({'error': f'Ollama error: {response.status_code}'})}\n\n"
                        return
                    async for line in response.aiter_lines():
                        if not line:
                            continue
                        yield f"data: {line}\n\n"
                        try:
                            chunk = json.loads(line)
                            if chunk.get("response"):
                                full_response.append(chunk["response"])
                            if chunk.get("done"):
                                _log_metrics(chunk, request.source_lang, request.target_lang)
                                result = "".join(full_response)
                                if result:
                                    _cache.set(
                                        request.source_lang,
                                        request.target_lang,
                                        request.code,
                                        result,
                                    )
                        except json.JSONDecodeError:
                            pass
        except httpx.HTTPError as exc:
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(stream_from_ollama(), media_type="text/event-stream")
