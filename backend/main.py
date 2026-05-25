import json
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from agent import refine_code
from cache import TranslationCache
from config import load_settings
from llm.client import OllamaClient
from logging_config import setup_logging
from services.generation import GenerationService

setup_logging()
logger = logging.getLogger("pl_translator.main")

_settings = load_settings()
_cache = TranslationCache(persist=_settings.cache_backend == "disk", path=_settings.cache_dir)
_llm = OllamaClient(_settings)
_generation_service = GenerationService(_llm, _settings)

logger.info(
    "pl-translator backend ready  model=%s ollama=%s cache=%s",
    _settings.model,
    _settings.ollama_url,
    _settings.cache_backend,
)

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
    logger.info(
        "ollama_metrics source=%s target=%s total_ms=%.0f load_ms=%.0f "
        "prompt_tokens=%d prompt_ms=%.0f gen_tokens=%d tokens_per_sec=%.1f",
        source_lang, target_lang, total_ms, load_ms,
        prompt_tokens, prompt_ms, eval_tokens, tokens_per_sec,
    )


@app.post("/generate")
async def generate(request: GenerateRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    logger.info("POST /generate lang=%s prompt_len=%d", request.source_lang, len(request.prompt))

    hit = _cache.get_generated(request.source_lang, request.prompt)
    if hit:
        logger.info("cache hit /generate lang=%s result_len=%d", request.source_lang, len(hit))
        async def _cached():
            yield f"data: {json.dumps({'response': hit, 'cached': True, 'done': True})}\n\n"
        return StreamingResponse(_cached(), media_type="text/event-stream")

    prompt = f"Write {request.source_lang} code for the following: {request.prompt}"

    async def _stream():
        full_response: list[str] = []
        try:
            async for chunk in _llm.generate_stream(prompt, GENERATE_SYSTEM_PROMPT):
                yield f"data: {json.dumps(chunk)}\n\n"
                if chunk.get("response"):
                    full_response.append(chunk["response"])
                if chunk.get("done"):
                    _log_metrics(chunk, request.source_lang, "generate")
                    result = "".join(full_response)
                    if result:
                        _cache.set_generated(request.source_lang, request.prompt, result)
        except Exception as exc:
            logger.warning("POST /generate error lang=%s: %s", request.source_lang, exc)
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


@app.post("/agent/generate")
async def agent_generate(request: GenerateRequest):
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    logger.info("POST /agent/generate lang=%s prompt_len=%d", request.source_lang, len(request.prompt))

    hit = _cache.get_generated(request.source_lang, request.prompt, agent=True)
    if hit:
        logger.info("cache hit /agent/generate lang=%s result_len=%d", request.source_lang, len(hit))
        async def _cached():
            yield f"data: {json.dumps({'event': 'done', 'code': hit, 'iterations': 0, 'cached': True})}\n\n"
        return StreamingResponse(_cached(), media_type="text/event-stream")

    async def _stream():
        async for event in _generation_service.generate(request.prompt, request.source_lang):
            yield f"data: {json.dumps(event)}\n\n"
            if event.get("event") == "done" and event.get("code"):
                _cache.set_generated(request.source_lang, request.prompt, event["code"], agent=True)

    return StreamingResponse(_stream(), media_type="text/event-stream")


@app.post("/refine")
async def refine(request: RefineRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="code must not be empty")
    if not request.prompt.strip():
        raise HTTPException(status_code=400, detail="prompt must not be empty")

    logger.info("POST /refine lang=%s code_len=%d prompt_len=%d", request.source_lang, len(request.code), len(request.prompt))

    async def _stream():
        try:
            code = await refine_code(_llm, request.code, request.prompt, request.source_lang)
            logger.info("POST /refine done lang=%s result_len=%d", request.source_lang, len(code))
        except Exception as exc:
            logger.warning("POST /refine error lang=%s: %s", request.source_lang, exc)
            yield f"data: {json.dumps({'event': 'error', 'error': str(exc)})}\n\n"
            return
        yield f"data: {json.dumps({'event': 'done', 'code': code, 'iterations': 1})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")


@app.post("/translate")
async def translate(request: TranslateRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="code must not be empty")

    logger.info(
        "POST /translate source=%s target=%s code_len=%d",
        request.source_lang, request.target_lang, len(request.code),
    )

    if request.source_lang == request.target_lang:
        logger.debug("translate same language, echoing source source=%s", request.source_lang)
        async def _same():
            yield f"data: {json.dumps({'response': request.code, 'done': True})}\n\n"
        return StreamingResponse(_same(), media_type="text/event-stream")

    hit = _cache.get(request.source_lang, request.target_lang, request.code)
    if hit:
        logger.info("cache hit source=%s target=%s result_len=%d", request.source_lang, request.target_lang, len(hit))
        async def _cached():
            yield f"data: {json.dumps({'response': hit, 'cached': True, 'done': True})}\n\n"
        return StreamingResponse(_cached(), media_type="text/event-stream")

    logger.debug("cache miss source=%s target=%s", request.source_lang, request.target_lang)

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
                        logger.debug("cache stored source=%s target=%s result_len=%d", request.source_lang, request.target_lang, len(result))
        except Exception as exc:
            logger.warning("POST /translate error source=%s target=%s: %s", request.source_lang, request.target_lang, exc)
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(_stream(), media_type="text/event-stream")
