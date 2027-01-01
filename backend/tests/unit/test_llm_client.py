from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import openai
import pytest

from app.core.exceptions import LLMAPIError
from app.services import llm_client
from app.services.llm_client import OpenAILLMProvider

REQUEST = httpx.Request("POST", "https://ki.invalid/v1/chat/completions")


def _status_error(error_type, status_code):
    return error_type(
        "interner Anbietertext", response=httpx.Response(status_code, request=REQUEST), body=None,
    )


@pytest.mark.parametrize("error, expected", [
    (_status_error(openai.InternalServerError, 503), "überlastet"),
    (_status_error(openai.RateLimitError, 429), "Anfragelimit"),
    (_status_error(openai.AuthenticationError, 401), "API-Key"),
    (_status_error(openai.BadRequestError, 400), "abgelehnt"),
    (_status_error(openai.NotFoundError, 404), "meldet einen Fehler"),
    (openai.APITimeoutError(REQUEST), "nicht rechtzeitig"),
])
async def test_provider_errors_become_german_messages_with_technical_detail(error, expected):
    provider = OpenAILLMProvider(model="test-modell")
    create = AsyncMock(side_effect=error)
    provider._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    with pytest.raises(LLMAPIError) as caught:
        await provider.complete("Prompt")

    assert expected in caught.value.message
    assert "interner Anbietertext" not in caught.value.message
    assert caught.value.detail == str(error)


@pytest.mark.parametrize("retry_delay, expected", [
    ("25872s", "in 7 Std. 12 Min. erneut"),
    ("3600s", "in 1 Std. 0 Min. erneut"),
    ("61s", "in 2 Min. erneut"),
    ("12.02s", "in 1 Min. erneut"),
    (None, "später erneut"),
])
async def test_rate_limit_message_names_the_wait_time_if_the_provider_sends_one(retry_delay, expected):
    details = [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": retry_delay}] if retry_delay else []
    body = [{"error": {"code": 429, "message": "Quota exceeded", "details": details}}]
    error = openai.RateLimitError(
        f"Error code: 429 - {body}", response=httpx.Response(429, request=REQUEST), body=body,
    )
    provider = OpenAILLMProvider(model="test-modell")
    create = AsyncMock(side_effect=error)
    provider._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    with pytest.raises(LLMAPIError) as caught:
        await provider.complete("Prompt")

    assert expected in caught.value.message


@pytest.mark.parametrize("model, extra_body", [
    ("gpt-5", {"reasoning_effort": "none"}),
    ("gpt-6-mini", {"reasoning_effort": "none"}),
    ("gpt-4o", None),
    ("gemini-3.5-flash-lite", None),
    ("gemini-3.8-flash", {"reasoning_effort": "low"}),
])
async def test_reasoning_is_reduced_where_the_model_allows_it(model, extra_body):
    provider = OpenAILLMProvider(model=model)
    answer = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Antwort"))])
    create = AsyncMock(return_value=answer)
    provider._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))

    assert await provider.complete("Prompt") == "Antwort"

    assert create.await_args.kwargs["extra_body"] == extra_body


def _rate_limit_error(retry_delay):
    return openai.RateLimitError(
        f"Error code: 429 - [{{'retryDelay': '{retry_delay}'}}]",
        response=httpx.Response(429, request=REQUEST), body=None,
    )


@pytest.mark.parametrize(("errors", "expected_waits", "succeeds"), [
    ([_rate_limit_error("27s")], [28], True),
    ([_rate_limit_error("27s"), _rate_limit_error("5s")], [28, 6], True),
    ([_rate_limit_error("27s")] * 3, [28, 28], False),
    ([_rate_limit_error("50788s")], [], False),
])
async def test_short_rate_limits_are_waited_out(monkeypatch, errors, expected_waits, succeeds):
    answer = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Antwort"))])
    provider = OpenAILLMProvider(model="test-modell")
    create = AsyncMock(side_effect=[*errors, answer])
    provider._client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    sleep = AsyncMock()
    monkeypatch.setattr(llm_client.asyncio, "sleep", sleep)

    if succeeds:
        assert await provider.complete("Prompt") == "Antwort"
    else:
        with pytest.raises(LLMAPIError) as caught:
            await provider.complete("Prompt")
        assert "Anfragelimit" in caught.value.message

    assert [call.args[0] for call in sleep.await_args_list] == expected_waits
