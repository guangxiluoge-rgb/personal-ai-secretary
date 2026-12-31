import json
from typing import AsyncIterator

import httpx

from app.services.ai_gateway import AIProvider, AIRequest, AIResponse


class OpenAICompatibleProvider(AIProvider):
    name = "openai_compatible"

    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    def _validate(self) -> None:
        if not self.base_url or not self.api_key or not self.model:
            raise RuntimeError("AI provider is not configured")

    def _payload(self, request: AIRequest) -> dict:
        return {
            "model": request.model or self.model,
            "messages": request.messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }

    async def chat(self, request: AIRequest) -> AIResponse:
        self._validate()
        payload = self._payload(request)
        headers = {"Authorization": f"Bearer {self.api_key}"}
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            data = response.json()
        usage = data.get("usage") or {}
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        return AIResponse(
            text=message.get("content") or "",
            provider=self.name,
            model=data.get("model") or payload["model"],
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            request_id=data.get("id"),
        )

    async def stream_chat(self, request: AIRequest) -> AsyncIterator[dict]:
        """Yield OpenAI-compatible SSE text deltas and usage when supplied by the server."""
        self._validate()
        payload = self._payload(request)
        payload["stream"] = True
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "text/event-stream",
        }
        timeout = httpx.Timeout(60.0, read=120.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST",
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue
                    try:
                        event = json.loads(raw)
                    except json.JSONDecodeError:
                        continue

                    model = event.get("model") or payload["model"]
                    usage = event.get("usage")
                    if usage:
                        yield {
                            "type": "usage",
                            "provider": self.name,
                            "model": model,
                            "input_tokens": usage.get("prompt_tokens", usage.get("input_tokens", 0)),
                            "output_tokens": usage.get("completion_tokens", usage.get("output_tokens", 0)),
                            "request_id": event.get("id"),
                        }

                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    content = delta.get("content")
                    if isinstance(content, str) and content:
                        yield {"type": "delta", "text": content}


class AIGateway:
    def __init__(self):
        self.providers: dict[str, AIProvider] = {}
        self.default_provider = ""

    def register(self, provider: AIProvider, default: bool = False):
        self.providers[provider.name] = provider
        if default or not self.default_provider:
            self.default_provider = provider.name

    async def chat(self, request: AIRequest, provider: str | None = None) -> AIResponse:
        name = provider or self.default_provider
        if name not in self.providers:
            raise RuntimeError("No AI provider configured")
        return await self.providers[name].chat(request)


gateway = AIGateway()
