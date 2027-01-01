# app/services/llm_client.py

import asyncio
import logging
import math
import re

from openai import AsyncOpenAI, APIError
from openai import APITimeoutError, AuthenticationError, BadRequestError, InternalServerError, RateLimitError
from openai.types.chat import ChatCompletion
from ..core.exceptions import LLMAPIError
from ..config import settings
from .llm_provider import LLMProvider


logger = logging.getLogger(__name__)

# Große Batches und die Suche nach doppelten Fragen brauchen für eine Antwort bis zu einer Minute und mehr.
REQUEST_TIMEOUT_SECONDS = 180.0

# Gleichzeitige Batches erreichen leicht das Limit pro Minute. Warten hilft dort, beim Limit pro Tag nicht.
MAX_RATE_LIMIT_WAIT_SECONDS = 60
MAX_RATE_LIMIT_WAITS = 2


def _get_retry_delay(error: RateLimitError) -> float | None:
    # Gemini nennt die Wartezeit im Fehlerkörper, zum Beispiel 'retryDelay': '25872s'.
    delay = re.search(r"'retryDelay': '(\d+(?:\.\d+)?)s'", str(error))
    return float(delay[1]) if delay else None


def _retry_hint(error: RateLimitError) -> str:
    delay = _get_retry_delay(error)
    if delay is None:
        return "später"

    hours, minutes = divmod(math.ceil(delay / 60), 60)
    return f"in {hours} Std. {minutes} Min." if hours else f"in {minutes} Min."


def _reasoning_options(model: str) -> dict[str, str] | None:
    # Neuere GPT-Modelle erlauben temperature nur ohne Reasoning, ältere kennen den Parameter nicht.
    if model.startswith(("gpt-5", "gpt-6")):
        return {"reasoning_effort": "none"}
    # Bei Gemini lässt sich das Nachdenken nur verringern. Lite-Modelle sind schon auf Tempo ausgelegt.
    if model.startswith("gemini-") and "lite" not in model:
        return {"reasoning_effort": "low"}
    return None


class OpenAILLMProvider:
    def __init__(self, model: str | None = None) -> None:
        self.model = model or settings.openai_model_name
        self._client: AsyncOpenAI | None = None

    def _get_client(self) -> AsyncOpenAI:
        if self._client is None:
            if not settings.openai_api_key:
                raise LLMAPIError(
                    "Für das KI-Modell ist auf diesem Server kein API-Key hinterlegt.",
                    detail="OPENAI_API_KEY missing",
                )

            self._client = AsyncOpenAI(
                api_key=settings.openai_api_key,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )

        return self._client

    async def _create_completion(self, client: AsyncOpenAI, **options) -> ChatCompletion:
        for _ in range(MAX_RATE_LIMIT_WAITS):
            try:
                return await client.chat.completions.create(**options)
            except RateLimitError as e:
                delay = _get_retry_delay(e)
                if delay is None or delay > MAX_RATE_LIMIT_WAIT_SECONDS:
                    raise
                logger.info("Rate limit of %s reached, waiting %s seconds", self.model, delay)
                await asyncio.sleep(delay + 1)
        return await client.chat.completions.create(**options)

    async def complete(self, prompt: str) -> str:
        prompt = prompt.strip()
        if not prompt:
            raise ValueError("prompt must not be empty")

        client = self._get_client()

        try:
            resp = await self._create_completion(
                client,
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a helpful assistant that returns only the requested output format.",
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.7,
                extra_body=_reasoning_options(self.model),
            )

            if not resp.choices:
                raise LLMAPIError("Das KI-Modell hat keine Antwort geliefert.")

            content = resp.choices[0].message.content
            if not content:
                raise LLMAPIError("Das KI-Modell hat eine leere Antwort geliefert.")

            return content.strip()

        # Bereits gewrappte Fehler nicht nochmals einwickeln.
        except LLMAPIError:
            raise
        # Granulare Exception-Handler geben dem Nutzer/Logging spezifische, lesbare Fehlermeldungen.
        except APITimeoutError as e:
            raise LLMAPIError(
                "Das KI-Modell hat nicht rechtzeitig geantwortet. Bitte versuchen Sie es erneut.",
                detail=str(e),
            )
        except RateLimitError as e:
            raise LLMAPIError(
                f"Das Anfragelimit des KI-Anbieters ist erreicht. Bitte versuchen Sie es {_retry_hint(e)} erneut.",
                detail=str(e),
            )
        except BadRequestError as e:
            raise LLMAPIError(
                "Der KI-Anbieter hat die Anfrage abgelehnt.",
                detail=str(e),
            )
        except AuthenticationError as e:
            raise LLMAPIError(
                "Der API-Key für das KI-Modell ist ungültig.",
                detail=str(e),
            )
        except InternalServerError as e:
            raise LLMAPIError(
                "Das KI-Modell ist gerade überlastet oder nicht erreichbar. "
                "Bitte versuchen Sie es in einigen Minuten erneut.",
                detail=str(e),
            )
        except APIError as e:
            raise LLMAPIError(
                "Der KI-Anbieter meldet einen Fehler. Bitte versuchen Sie es später erneut.",
                detail=str(e),
            )
        except Exception as e:
            raise LLMAPIError(
                "Bei der Anfrage an das KI-Modell ist ein unerwarteter Fehler aufgetreten.",
                detail=str(e),
            )


_default_llm_provider: LLMProvider = OpenAILLMProvider()


def get_default_llm_provider() -> LLMProvider:
    return _default_llm_provider
