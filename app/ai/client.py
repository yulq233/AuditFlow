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
