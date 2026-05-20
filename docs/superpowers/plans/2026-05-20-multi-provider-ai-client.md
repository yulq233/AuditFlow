# Multi-Provider AI Client Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the Anthropic-only AI client with an OpenAI-compatible client that supports Qwen, DeepSeek, GLM, MiniMax, Kimi, GPT, Gemini and any other OpenAI-compatible provider through `base_url` configuration.

**Architecture:** Replace `anthropic` SDK with `openai` SDK in `app/ai/client.py`. The `AIClient` abstract interface and `AIResponse` dataclass remain unchanged — all 4 service callers (`classify`, `split`, `extract`, `risk`) are unaffected. Configuration changes from `anthropic_api_key`/`anthropic_model` to `ai_api_key`/`ai_base_url`/`ai_model`. Structured output uses OpenAI `response_format` with `json_schema` type, falling back to prompt-based JSON extraction when the model doesn't support it.

**Tech Stack:** openai>=1.30.0 (async), pydantic-settings

---

## File Structure

| Action | Path | Responsibility |
|--------|------|----------------|
| Modify | `pyproject.toml` | Replace `anthropic` dependency with `openai` |
| Modify | `app/config.py` | Rename AI config fields, add `ai_base_url` |
| Modify | `.env` | Update env var names and values |
| Modify | `app/ai/client.py` | Replace AnthropicClient with OpenAIClient |
| Modify | `tests/test_ai_client.py` | Update mock client class name |
| Modify | `app/services/registry.py` | No change needed (doesn't reference client directly) |

Files NOT changed (interface unchanged):
- `app/services/classify.py` — calls `get_client().generate()` with same signature
- `app/services/split.py` — calls `get_client().generate()` with same signature
- `app/services/extract.py` — calls `get_client().generate()` with same signature
- `app/services/risk.py` — calls `get_client().generate()` with same signature
- `app/ai/prompts.py` — prompt text unchanged
- `app/ai/schemas.py` — schema definitions unchanged

---

### Task 1: Replace Anthropic dependency with OpenAI in pyproject.toml

**Files:**
- Modify: `pyproject.toml`

- [ ] **Step 1: Update dependency**

In `pyproject.toml`, change line 14 from:

```
    "anthropic>=0.54.0",
```

to:

```
    "openai>=1.30.0",
```

- [ ] **Step 2: Install new dependency**

Run: `cd D:/AI/Codex/auditFlow && python -m pip install -e ".[dev]"`
Expected: `openai` installed successfully

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add pyproject.toml && git commit -m "chore: replace anthropic dependency with openai"
```

---

### Task 2: Update configuration fields

**Files:**
- Modify: `app/config.py`
- Modify: `.env`

- [ ] **Step 1: Update config.py**

Replace the AI section in `app/config.py` (lines 17-19) from:

```python
    # AI
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-4-6"
```

to:

```python
    # AI
    ai_api_key: str | None = None
    ai_base_url: str | None = None
    ai_model: str = "qwen3.6-plus-2026-04-02"
```

- [ ] **Step 2: Update .env**

Replace the AI section in `.env` (lines 6-10) from:

```ini
# Anthropic AI API Key（AI 识别必需）
ANTHROPIC_API_KEY=sk-de69052fe4c2456d997249bcb7cedf0b

# AI 模型（默认 claude-sonnet-4-6）
ANTHROPIC_MODEL=qwen3.6-plus-2026-04-02
```

to:

```ini
# AI API Key（AI 识别必需）
AI_API_KEY=sk-de69052fe4c2456d997249bcb7cedf0b

# AI API Base URL（不同提供商不同，留空则使用 OpenAI 官方）
AI_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1

# AI 模型名称
AI_MODEL=qwen3.6-plus-2026-04-02
```

- [ ] **Step 3: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/config.py .env && git commit -m "feat: update AI config to multi-provider (ai_api_key, ai_base_url, ai_model)"
```

---

### Task 3: Rewrite AI client with OpenAI SDK

**Files:**
- Modify: `app/ai/client.py`
- Modify: `tests/test_ai_client.py`

This is the core task. Replace the entire `app/ai/client.py` implementation while keeping `AIClient`, `AIResponse`, and `get_client()` interface unchanged.

- [ ] **Step 1: Write failing test for new client**

Replace entire content of `tests/test_ai_client.py` with:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/test_ai_client.py -v`
Expected: FAIL — `ImportError: cannot import name 'OpenAIClient'`

- [ ] **Step 3: Rewrite app/ai/client.py**

Replace entire content of `app/ai/client.py` with:

```python
from __future__ import annotations

import base64
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

from openai import AsyncOpenAI

from app.config import settings

logger = logging.getLogger("auditflow.ai")


@dataclass
class AIResponse:
    content: str
    model: str
    input_tokens: int
    output_tokens: int
    structured_output: dict | None = None


class AIClient(ABC):
    @abstractmethod
    async def generate(
        self,
        system_prompt: str,
        user_message: str,
        *,
        json_schema: dict | None = None,
        images: list[bytes] | None = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> AIResponse:
        ...


class OpenAIClient(AIClient):
    def __init__(self, api_key: str | None = None, base_url: str | None = None, model: str | None = None):
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
        )
        self._model = model or settings.ai_model

    async def generate(
        self,
        system_prompt: str,
        user_message: str,
        *,
        json_schema: dict | None = None,
        images: list[bytes] | None = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> AIResponse:
        content_parts: list[dict] = []

        if images:
            for img in images:
                b64 = base64.b64encode(img).decode("utf-8")
                content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                })

        content_parts.append({"type": "text", "text": user_message})

        kwargs: dict = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content_parts},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if json_schema:
            kwargs["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": "extract_document",
                    "strict": False,
                    "schema": json_schema,
                },
            }

        try:
            response = await self._client.chat.completions.create(**kwargs)
        except Exception as e:
            err_str = str(e)
            if json_schema and ("json_schema" in err_str.lower() or "response_format" in err_str.lower() or "not supported" in err_str.lower()):
                logger.warning("Model does not support json_schema response_format, falling back to prompt-based extraction: %s", err_str)
                return await self._generate_with_prompt_json(system_prompt, user_message, json_schema, images, temperature, max_tokens)
            raise

        choice = response.choices[0]
        text_content = choice.message.content or ""

        input_tokens = 0
        output_tokens = 0
        if response.usage:
            input_tokens = response.usage.prompt_tokens
            output_tokens = response.usage.completion_tokens

        structured_output = None
        if text_content.strip():
            try:
                structured_output = json.loads(text_content.strip())
            except json.JSONDecodeError:
                pass

        return AIResponse(
            content=text_content,
            model=response.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            structured_output=structured_output,
        )

    async def _generate_with_prompt_json(
        self,
        system_prompt: str,
        user_message: str,
        json_schema: dict,
        images: list[bytes] | None,
        temperature: float,
        max_tokens: int,
    ) -> AIResponse:
        """Fallback: append JSON schema instruction to prompt, parse response manually."""
        schema_hint = (
            f"\n\n请严格按照以下 JSON Schema 输出结果，不要输出任何其他内容：\n"
            f"```json\n{json.dumps(json_schema, ensure_ascii=False, indent=2)}\n```"
        )
        enhanced_message = user_message + schema_hint

        content_parts: list[dict] = []
        if images:
            for img in images:
                b64 = base64.b64encode(img).decode("utf-8")
                content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                })
        content_parts.append({"type": "text", "text": enhanced_message})

        response = await self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content_parts},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )

        choice = response.choices[0]
        text_content = choice.message.content or ""

        input_tokens = 0
        output_tokens = 0
        if response.usage:
            input_tokens = response.usage.prompt_tokens
            output_tokens = response.usage.completion_tokens

        structured_output = None
        # Try to extract JSON from markdown code blocks
        json_text = text_content.strip()
        if "```json" in json_text:
            start = json_text.index("```json") + 7
            end = json_text.index("```", start)
            json_text = json_text[start:end].strip()
        elif "```" in json_text:
            start = json_text.index("```") + 3
            end = json_text.index("```", start)
            json_text = json_text[start:end].strip()

        try:
            structured_output = json.loads(json_text)
        except json.JSONDecodeError:
            pass

        return AIResponse(
            content=text_content,
            model=response.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            structured_output=structured_output,
        )


_client: OpenAIClient | None = None


def get_client() -> OpenAIClient:
    global _client
    if _client is None:
        _client = OpenAIClient(
            api_key=settings.ai_api_key,
            base_url=settings.ai_base_url,
            model=settings.ai_model,
        )
    return _client
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/test_ai_client.py -v`
Expected: 2 tests PASS

- [ ] **Step 5: Run full test suite for regressions**

Run: `cd D:/AI/Codex/auditFlow && python -m pytest tests/ -v`
Expected: All tests PASS (mock client unchanged behavior, no real API calls in tests)

- [ ] **Step 6: Commit**

```bash
cd D:/AI/Codex/auditFlow && git add app/ai/client.py tests/test_ai_client.py && git commit -m "feat: replace AnthropicClient with OpenAIClient for multi-provider support"
```

---

### Task 4: Verify end-to-end with real provider

**Files:** None (verification only)

- [ ] **Step 1: Start backend**

```bash
cd D:/AI/Codex/auditFlow && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- [ ] **Step 2: Verify health endpoint**

Run: `curl -s http://127.0.0.1:8000/health`
Expected: `{"status":"ok"}`

- [ ] **Step 3: Test AI call with curl**

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/tasks \
  -H "Authorization: Bearer dev-api-key-change-in-production" \
  -H "Content-Type: application/json" \
  -d '{"project_name":"测试","entity_name":"测试单位"}'
```

Expected: `{"success":true,"data":{"task_id":"...","status":"created"}}`

Note: Full AI pipeline test requires file upload + run trigger. The above verifies the server starts correctly with new client.

---

## Self-Review

**1. Spec coverage:**
- Replace Anthropic SDK with OpenAI SDK → Task 3 ✅
- Support Qwen/DeepSeek/GLM/MiniMax/Kimi/GPT/Gemini via base_url → Task 2 + Task 3 ✅
- Configuration fields renamed → Task 2 ✅
- Structured output with json_schema → Task 3 ✅
- Fallback for models that don't support json_schema → Task 3 (`_generate_with_prompt_json`) ✅
- Image/multimodal support → Task 3 (image_url with base64 data URI) ✅
- All 4 service callers unchanged → Verified, interface preserved ✅

**2. Placeholder scan:** No TBD/TODO found. All steps contain complete code.

**3. Type consistency:** `OpenAIClient` constructor takes `(api_key, base_url, model)` — matches `get_client()` call in Task 3. `AIResponse` dataclass unchanged. `AIClient.generate()` signature unchanged.
