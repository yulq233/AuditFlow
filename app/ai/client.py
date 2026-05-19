from __future__ import annotations

import base64
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

import anthropic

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


class AnthropicClient(AIClient):
    def __init__(self, api_key: str | None = None, model: str = "claude-sonnet-4-6"):
        self._client = anthropic.AsyncAnthropic(api_key=api_key)
        self._model = model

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
        content_blocks: list[dict] = []

        if images:
            for img in images:
                content_blocks.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": base64.b64encode(img).decode("utf-8"),
                    },
                })

        content_blocks.append({"type": "text", "text": user_message})

        kwargs: dict = {
            "model": self._model,
            "system": system_prompt,
            "messages": [{"role": "user", "content": content_blocks}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if json_schema:
            kwargs["tools"] = [{
                "name": "extract_document",
                "description": "Extract structured data from document",
                "input_schema": json_schema,
            }]
            kwargs["tool_choice"] = {"type": "tool", "name": "extract_document"}

        response = await self._client.messages.create(**kwargs)

        input_tokens = response.usage.input_tokens if response.usage else 0
        output_tokens = response.usage.output_tokens if response.usage else 0

        structured_output = None
        text_content = ""

        for block in response.content:
            if block.type == "tool_use":
                structured_output = block.input
            elif block.type == "text":
                text_content += block.text

        if structured_output is None and text_content.strip():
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


_client: AnthropicClient | None = None


def get_client() -> AnthropicClient:
    global _client
    if _client is None:
        _client = AnthropicClient()
    return _client
