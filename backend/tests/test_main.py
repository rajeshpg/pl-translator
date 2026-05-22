import pytest
import json
from httpx import AsyncClient, ASGITransport
from unittest.mock import patch, AsyncMock, MagicMock

pytest_plugins = ["pytest_asyncio"]


@pytest.fixture
def app():
    from main import app
    return app


@pytest.mark.asyncio
async def test_translate_empty_code_returns_400(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/translate", json={
            "source_lang": "python",
            "target_lang": "javascript",
            "code": ""
        })
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_translate_missing_fields_returns_422(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/translate", json={"source_lang": "python"})
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_translate_same_language_streams_source(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/translate", json={
            "source_lang": "python",
            "target_lang": "python",
            "code": "x = 1"
        })
    assert response.status_code == 200
    assert "x = 1" in response.text


@pytest.mark.asyncio
async def test_translate_ollama_unavailable_streams_error(app):
    import httpx

    class _FailingContextManager:
        async def __aenter__(self):
            raise httpx.ConnectError("connection refused")

        async def __aexit__(self, *args):
            pass

    def mock_stream(*args, **kwargs):
        return _FailingContextManager()

    with patch("httpx.AsyncClient.stream", mock_stream):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/translate", json={
                "source_lang": "python",
                "target_lang": "javascript",
                "code": "x = 1"
            })
    assert response.status_code == 200
    assert "error" in response.text.lower() or "unavailable" in response.text.lower()
