from dataclasses import dataclass
from typing import Any, AsyncIterator, Protocol


@dataclass
class AIRequest:
    user_id: int
    messages: list[dict[str, str]]
    model: str | None = None
    temperature: float = 0.2
    max_tokens: int = 2000
    metadata: dict[str, Any] | None = None


@dataclass
class AIResponse:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    request_id: str | None = None


class AIProvider(Protocol):
    name: str

    async def chat(self, request: AIRequest) -> AIResponse: ...


class AIGateway:
    """Small provider registry used by the API and background health workflows."""

    def __init__(self):
        self.providers: dict[str, AIProvider] = {}
        self.default_provider = ""

    def register(self, provider: AIProvider, default: bool = False) -> None:
        self.providers[provider.name] = provider
        if default or not self.default_provider:
            self.default_provider = provider.name

    def _provider(self, provider: str | None = None) -> AIProvider:
        name = provider or self.default_provider
        if name not in self.providers:
            raise RuntimeError("No AI provider configured")
        return self.providers[name]

    async def chat(self, request: AIRequest, provider: str | None = None) -> AIResponse:
        return await self._provider(provider).chat(request)

    async def stream_chat(
        self, request: AIRequest, provider: str | None = None
    ) -> AsyncIterator[dict[str, Any]]:
        selected = self._provider(provider)
        stream_method = getattr(selected, "stream_chat", None)
        if callable(stream_method):
            async for event in stream_method(request):
                yield event
            return

        response = await selected.chat(request)
        if response.text:
            yield {"type": "delta", "text": response.text}
        yield {
            "type": "usage",
            "provider": response.provider,
            "model": response.model,
            "input_tokens": response.input_tokens,
            "output_tokens": response.output_tokens,
            "request_id": response.request_id,
        }


gateway = AIGateway()
