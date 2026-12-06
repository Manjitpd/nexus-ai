import logging
from collections.abc import Sequence

from app.core.config import get_settings
from app.services.llm.types import LLMError, LLMResult, ToolCallRequest


logger = logging.getLogger(__name__)


class GroqLLM:
    """Groq chat completions. The API key stays in this object and is never returned."""

    def __init__(self, api_key: str, model: str, timeout: float, client=None) -> None:
        if not api_key.strip():
            raise LLMError("missing_api_key", "The language model is not configured.")
        self._model = model
        self._timeout = timeout
        if client is None:
            from groq import Groq

            client = Groq(api_key=api_key, timeout=timeout)
        self._client = client

    @classmethod
    def from_settings(cls) -> "GroqLLM":
        settings = get_settings()
        return cls(
            api_key=settings.groq_api_key,
            model=settings.groq_model,
            timeout=settings.groq_timeout_seconds,
        )

    def complete(self, messages: Sequence[dict], tools: Sequence[dict] | None = None) -> LLMResult:
        from groq import APIConnectionError, APIStatusError, APITimeoutError, RateLimitError

        kwargs: dict = {
            "model": self._model,
            "messages": list(messages),
            "temperature": 0.1,
            "timeout": self._timeout,
        }
        if tools:
            kwargs["tools"] = list(tools)
            kwargs["tool_choice"] = "auto"
        try:
            response = self._client.chat.completions.create(**kwargs)
        except RateLimitError as exc:
            raise LLMError("rate_limited", "The language model is rate limited. Try again shortly.") from exc
        except APITimeoutError as exc:
            raise LLMError("timeout", "The language model timed out.") from exc
        except APIConnectionError as exc:
            raise LLMError("unavailable", "The language model could not be reached.") from exc
        except APIStatusError as exc:
            detail = ""
            body = getattr(exc, "body", None)
            if isinstance(body, dict):
                error = body.get("error")
                if isinstance(error, dict):
                    detail = str(error.get("message") or "")
            if settings_key := get_settings().groq_api_key:
                detail = detail.replace(settings_key, "[redacted]")
            logger.warning(
                "Groq request failed with HTTP %s: %s",
                getattr(exc, "status_code", "unknown"),
                detail[:180],
            )
            raise LLMError("unavailable", "The language model request failed.") from exc

        choices = getattr(response, "choices", None) or []
        if not choices:
            raise LLMError("unavailable", "The language model request failed.")
        message = choices[0].message
        tool_calls = []
        for call in getattr(message, "tool_calls", None) or []:
            function = getattr(call, "function", None)
            name = getattr(function, "name", "") if function is not None else ""
            arguments = getattr(function, "arguments", "") if function is not None else ""
            tool_calls.append(
                ToolCallRequest(
                    id=str(getattr(call, "id", "") or ""),
                    name=str(name),
                    arguments=arguments if isinstance(arguments, str) else "",
                )
            )
        content = getattr(message, "content", None)
        return LLMResult(content=content if isinstance(content, str) else None, tool_calls=tool_calls)
