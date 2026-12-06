import httpx
import pytest
from groq import APITimeoutError, RateLimitError

from app.services.llm.groq_client import GroqLLM
from app.services.llm.types import LLMError


SECRET = "super-secret-groq-key"


class _Function:
    def __init__(self, name: str, arguments: str) -> None:
        self.name = name
        self.arguments = arguments


class _ToolCall:
    def __init__(self, call_id: str, name: str, arguments: str) -> None:
        self.id = call_id
        self.function = _Function(name, arguments)


class _Message:
    def __init__(self, content, tool_calls) -> None:
        self.content = content
        self.tool_calls = tool_calls


class _Choice:
    def __init__(self, message: _Message) -> None:
        self.message = message


class _Response:
    def __init__(self, message: _Message) -> None:
        self.choices = [_Choice(message)]


class _Completions:
    def __init__(self, response: _Response) -> None:
        self.response = response
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self.response


class _Client:
    def __init__(self, response: _Response) -> None:
        self.chat = type("Chat", (), {})()
        self.chat.completions = _Completions(response)


def test_groq_completion_parses_text_and_tool_calls():
    response = _Response(
        _Message(
            "The hotel ceiling is Rs 5000 per night.",
            [_ToolCall("call-1", "search_knowledge_base", '{"query":"hotel ceiling"}')],
        )
    )
    client = _Client(response)
    llm = GroqLLM(api_key=SECRET, model="llama-3.3-70b-versatile", timeout=5, client=client)

    result = llm.complete([{"role": "user", "content": "hotel limit"}], tools=[{"type": "function"}])

    assert result.content == "The hotel ceiling is Rs 5000 per night."
    assert result.tool_calls[0].name == "search_knowledge_base"
    assert result.tool_calls[0].arguments == '{"query":"hotel ceiling"}'
    assert client.chat.completions.kwargs["model"] == "llama-3.3-70b-versatile"
    assert SECRET not in str(client.chat.completions.kwargs)


def test_groq_rate_limit_and_timeout_hide_the_api_key():
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(429, request=request)

    class RateClient:
        def __init__(self) -> None:
            self.chat = type("Chat", (), {})()
            self.chat.completions = self

        def create(self, **_kwargs):
            raise RateLimitError(f"limit {SECRET}", response=response, body=None)

    class TimeoutClient:
        def __init__(self) -> None:
            self.chat = type("Chat", (), {})()
            self.chat.completions = self

        def create(self, **_kwargs):
            raise APITimeoutError(request)

    with pytest.raises(LLMError) as rate_error:
        GroqLLM(api_key=SECRET, model="llama-3.3-70b-versatile", timeout=5, client=RateClient()).complete([])
    with pytest.raises(LLMError) as timeout_error:
        GroqLLM(api_key=SECRET, model="llama-3.3-70b-versatile", timeout=5, client=TimeoutClient()).complete([])

    assert rate_error.value.code == "rate_limited"
    assert timeout_error.value.code == "timeout"
    assert SECRET not in rate_error.value.message
    assert SECRET not in timeout_error.value.message


def test_missing_api_key_does_not_construct_a_client():
    with pytest.raises(LLMError) as missing:
        GroqLLM(api_key="  ", model="llama-3.3-70b-versatile", timeout=5, client=object())

    assert missing.value.code == "missing_api_key"
    assert "key" not in missing.value.message.lower() or "not configured" in missing.value.message
