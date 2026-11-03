import json
import os
import re
import time
from typing import TypeVar

from dotenv import load_dotenv
from groq import BadRequestError, Groq, RateLimitError
from pydantic import BaseModel, ValidationError

from .base import LLMProvider

load_dotenv()

T = TypeVar("T", bound=BaseModel)


class GroqProvider(LLMProvider):
    def __init__(self) -> None:
        api_key = os.getenv("GROQ_API_KEY")

        if not api_key:
            raise ValueError(
                "GROQ_API_KEY is not configured."
            )

        self.client = Groq(
            api_key=api_key,
            max_retries=0,
        )

        self.model = os.getenv(
            "GROQ_MODEL",
            "openai/gpt-oss-20b",
        )

        self.max_attempts = int(
            os.getenv("GROQ_MAX_ATTEMPTS", "3")
        )

        self.rate_limit_wait = int(
            os.getenv("GROQ_RATE_LIMIT_WAIT", "15")
        )

    def _extract_retry_seconds(
        self,
        error: Exception,
    ) -> float:
        """
        Extract Groq's suggested retry delay from a
        rate-limit error message.

        Example:
        'Please try again in 4.77s.'
        """

        match = re.search(
            r"try again in\s+([0-9]+(?:\.[0-9]+)?)s",
            str(error),
            re.IGNORECASE,
        )

        if match:
            return float(match.group(1))

        return float(self.rate_limit_wait)

    def _is_daily_quota_exhausted(
        self,
        error: Exception,
    ) -> bool:
        """Identify daily token/request quota exhaustion."""
        message = str(error).lower()

        daily_indicators = (
            "tokens per day",
            "requests per day",
            "daily token limit",
            "daily request limit",
            "per day (tpd)",
            "tpd limit",
        )

        return any(
            indicator in message
            for indicator in daily_indicators
        )

    def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        max_completion_tokens: int = 4000,
    ) -> T:
        schema = response_model.model_json_schema()

        last_error: Exception | None = None

        for attempt in range(
            1,
            self.max_attempts + 1,
        ):
            current_prompt = prompt

            if attempt > 1:
                current_prompt = f"""
Retry the same task.

Return ONLY valid JSON matching the required schema.
Do not include Markdown.
Do not include explanations.
Keep the response concise.

Original task:
{prompt}
"""

            try:
                response = (
                    self.client.chat.completions.create(
                        model=self.model,
                        messages=[
                            {
                                "role": "user",
                                "content": current_prompt,
                            }
                        ],
                        response_format={
                            "type": "json_schema",
                            "json_schema": {
                                "name": response_model.__name__,
                                "schema": schema,
                                "strict": True,
                            },
                        },
                        reasoning_effort="low",
                        max_completion_tokens=(
                            max_completion_tokens
                        ),
                        temperature=0.0,
                    )
                )

                choice = response.choices[0]
                message = choice.message
                content = message.content

                usage = getattr(response, "usage", None)

                completion_tokens = (
                    getattr(usage, "completion_tokens", None)
                    if usage is not None
                    else None
                )

                prompt_tokens = (
                    getattr(usage, "prompt_tokens", None)
                    if usage is not None
                    else None
                )

                print(
                    "[Groq diagnostics] "
                    f"model={self.model}, "
                    f"finish_reason={choice.finish_reason}, "
                    f"prompt_tokens={prompt_tokens}, "
                    f"completion_tokens={completion_tokens}, "
                    f"content_chars={len(content or '')}"
                )

                if choice.finish_reason == "length":
                    raise RuntimeError(
                        "Groq returned an incomplete response because it "
                        "reached the completion-token limit. "
                        f"model={self.model}, "
                        f"response_model={response_model.__name__}, "
                        f"completion_tokens={completion_tokens}, "
                        f"prompt_tokens={prompt_tokens}. "
                        "Reduce the requested output or generate the content "
                        "in smaller stages before retrying."
                    )

                if getattr(message, "refusal", None):
                    raise ValueError(
                        "Groq refused the structured generation request."
                    )

                if not content:
                    raise ValueError(
                        "Groq returned an empty "
                        "structured response."
                    )

                data = json.loads(content)

                return response_model.model_validate(
                    data
                )

            except RateLimitError as exc:
                last_error = exc

                # Diagnostic only: expose the provider's actual
                # rate-limit message without printing credentials.
                detail = str(exc)[:1200]
                print(
                    "[Groq rate-limit diagnostic] "
                    f"attempt={attempt}/{self.max_attempts}, "
                    f"status={getattr(exc, 'status_code', None)}, "
                    f"error={detail}"
                )

                # Daily quota cannot be recovered by waiting
                # for a short TPM retry window.
                if self._is_daily_quota_exhausted(exc):
                    raise RuntimeError(
                        "Groq daily quota exhausted. "
                        "No further API retries were attempted. "
                        f"Provider error: {detail}"
                    ) from exc

                if attempt >= self.max_attempts:
                    raise RuntimeError(
                        "Groq rate limit or quota reached "
                        f"after {self.max_attempts} attempts. "
                        f"Last provider error: {detail}. "
                        "Check the reported limit and retry guidance "
                        "before running production again."
                    ) from exc

                retry_seconds = (
                    self._extract_retry_seconds(exc)
                )

                # Add a safety buffer because Groq's
                # rolling TPM window may not reset exactly
                # at the reported second.
                wait_seconds = max(
                    retry_seconds + 2.0,
                    float(self.rate_limit_wait),
                )

                time.sleep(wait_seconds)

            except BadRequestError as exc:
                last_error = exc

                error_text = str(exc)

                if "json_validate_failed" not in error_text:
                    raise

                if attempt >= self.max_attempts:
                    raise

                time.sleep(
                    0.5 * attempt
                )

            except ValidationError as exc:
                print(
                    "[Groq validation diagnostic] "
                    f"model={self.model}, "
                    f"response_model={response_model.__name__}, "
                    f"attempt={attempt}/{self.max_attempts}"
                )

                for error in exc.errors()[:8]:
                    print(
                        "[Groq schema error] "
                        f"location={error.get('loc')}, "
                        f"type={error.get('type')}, "
                        f"message={error.get('msg')}"
                    )

                # Temporarily stop here so we can inspect the actual
                # schema failure instead of consuming more quota.
                raise

            except json.JSONDecodeError as exc:
                print(
                    "[Groq JSON diagnostic] "
                    f"attempt={attempt}/{self.max_attempts}, "
                    f"error={exc.msg}, "
                    f"position={exc.pos}"
                )

                last_error = exc

                if attempt >= self.max_attempts:
                    raise

                time.sleep(0.5 * attempt)

            except ValueError as exc:
                print(
                    "[Groq value diagnostic] "
                    f"attempt={attempt}/{self.max_attempts}, "
                    f"type={type(exc).__name__}, "
                    f"error={str(exc)[:500]}"
                )

                last_error = exc

                if attempt >= self.max_attempts:
                    raise

                time.sleep(0.5 * attempt)

        raise RuntimeError(
            "Structured generation failed after "
            f"{self.max_attempts} attempts."
        ) from last_error