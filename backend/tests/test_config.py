import pytest
from config import Settings, load_settings


def test_load_settings_uses_defaults():
    s = load_settings()
    assert s.ollama_url == "http://localhost:11434"
    assert s.model == "hf.co/Qwen/Qwen2.5-Coder-14B-Instruct-GGUF:latest"
    assert s.timeout == 120.0
    assert s.max_agent_iterations == 3
    assert s.cache_backend == "memory"
    assert s.cache_dir == ".cache/chromadb"
    assert s.cors_origin == "http://localhost:5173"


def test_load_settings_reads_env_vars(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://remote:11434")
    monkeypatch.setenv("OLLAMA_MODEL", "llama3")
    monkeypatch.setenv("OLLAMA_TIMEOUT", "60.0")
    monkeypatch.setenv("MAX_AGENT_ITERATIONS", "5")
    monkeypatch.setenv("CACHE_BACKEND", "disk")
    monkeypatch.setenv("CACHE_DIR", "/tmp/cache")
    monkeypatch.setenv("CORS_ORIGIN", "http://myapp:3000")
    s = load_settings()
    assert s.ollama_url == "http://remote:11434"
    assert s.model == "llama3"
    assert s.timeout == 60.0
    assert s.max_agent_iterations == 5
    assert s.cache_backend == "disk"
    assert s.cache_dir == "/tmp/cache"
    assert s.cors_origin == "http://myapp:3000"


def test_settings_is_immutable():
    s = load_settings()
    with pytest.raises((AttributeError, TypeError)):
        s.ollama_url = "something else"
