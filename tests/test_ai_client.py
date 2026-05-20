import pytest

from app.ai.client import OpenAIClient, AIResponse


class MockOpenAIClient(OpenAIClient):
    """Mock client that returns canned responses without API calls."""
    def __init__(self):
        self._model = "mock-model"

    async def generate(self, system_prompt, user_message, *, json_schema=None, images=None, temperature=0.1, max_tokens=4096):
        return AIResponse(
            content='{"test": "ok"}',
            model="mock-model",
            input_tokens=10,
            output_tokens=5,
            structured_output={
                "document_type": "增值税发票",
                "document_shape": "single_document",
                "confidence": 0.95,
                "reason": "mock",
            },
        )


@pytest.mark.asyncio
async def test_mock_client_returns_structured():
    client = MockOpenAIClient()
    resp = await client.generate(
        system_prompt="test",
        user_message="test",
    )
    assert resp.structured_output["document_type"] == "增值税发票"
    assert resp.model == "mock-model"


@pytest.mark.asyncio
async def test_client_singleton():
    from app.ai.client import get_client, _client
    import app.ai.client as client_module
    # Reset singleton for test
    client_module._client = None
    c1 = get_client()
    c2 = get_client()
    assert c1 is c2
    # Clean up
    client_module._client = None
