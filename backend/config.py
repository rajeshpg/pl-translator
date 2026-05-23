import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    ollama_url: str
    model: str
    timeout: float
    max_agent_iterations: int
    cache_backend: str
    cache_dir: str
    cors_origin: str


def load_settings() -> Settings:
    return Settings(
        ollama_url=os.getenv("OLLAMA_URL", "http://localhost:11434"),
        model=os.getenv("OLLAMA_MODEL", "hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest"),
        timeout=float(os.getenv("OLLAMA_TIMEOUT", "120.0")),
        max_agent_iterations=int(os.getenv("MAX_AGENT_ITERATIONS", "3")),
        cache_backend=os.getenv("CACHE_BACKEND", "memory"),
        cache_dir=os.getenv("CACHE_DIR", ".cache/chromadb"),
        cors_origin=os.getenv("CORS_ORIGIN", "http://localhost:5173"),
    )
