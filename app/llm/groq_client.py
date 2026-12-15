import json
import os
import re
import time
from typing import TypeVar

from dotenv import dotenv_values
from groq import BadRequestError, Groq, RateLimitError
from pydantic import BaseModel, ValidationError

from app.settings import Settings
from .base import LLMProvider
from .tpm_limiter import SlidingWindowTPMLimiter, get_shared_tpm_limiter

T = TypeVar("T", bound=BaseModel)


class GroqProvider(LLMProvider):
    def __init__(self) -> None:
        env_file_values = dotenv_values(".env")

        def _cfg(key: str, default: str | None = None) -> str | None:
            return os.getenv(key) or env_file_values.get(key) or default

        api_key = _cfg("GROQ_API_KEY")

        if not api_key:
            raise ValueError(
                "GROQ_API_KEY is not configured."
            )

        self.client = Groq(
            api_key=api_key,
            max_retries=0,
        )

        self.model = _cfg(
            "GROQ_MODEL",
            "openai/gpt-oss-20b",
        )

        self.max_attempts = int(
            _cfg("GROQ_MAX_ATTEMPTS", "3")
        )

        self.rate_limit_wait = int(
            _cfg("GROQ_RATE_LIMIT_WAIT", "15")
        )

        self.max_rate_limit_retries = int(
            _cfg("GROQ_MAX_RATE_LIMIT_RETRIES", "6")
        )

        settings = Settings()
        self.tpm_budget = int(
            _cfg("GROQ_TPM_BUDGET", str(settings.groq_tpm_budget))
        )
        self.tpm_window_seconds = float(
            _cfg(
                "GROQ_TPM_WINDOW_SECONDS",
                str(settings.groq_tpm_window_seconds),
            )
        )
        self.tpm_soft_limit_ratio = float(
            _cfg(
                "GROQ_TPM_SOFT_LIMIT_RATIO",
                str(settings.groq_tpm_soft_limit_ratio),
            )
        )
        self.tpm_limiter = get_shared_tpm_limiter(
            model=self.model,
            tpm_budget=self.tpm_budget,
            window_seconds=self.tpm_window_seconds,
            soft_limit_ratio=self.tpm_soft_limit_ratio,
        )

    def _get_tpm_limiter(self) -> SlidingWindowTPMLimiter | None:
        limiter = getattr(self, "tpm_limiter", None)
        if limiter is not None and limiter.tpm_budget > 0:
            return limiter
        budget = getattr(self, "tpm_budget", 0)
        if budget and int(budget) > 0:
            return get_shared_tpm_limiter(
                model=self.model,
                tpm_budget=int(budget),
                window_seconds=getattr(self, "tpm_window_seconds", 60.0),
            )
        return None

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

    @classmethod
    def _build_compact_schema_guide(
        cls,
        response_model: type[BaseModel],
    ) -> str:
        """
        Build an ultra-concise JSON key guide for json_object fallback mode.

        Lists top-level and nested object keys with minimal tokens so the model
        does not flatten nested objects or emit extra unpermitted keys.
        """
        schema = response_model.model_json_schema()
        defs = schema.get("$defs", {})
        lines: list[str] = [
            f"REQUIRED JSON STRUCTURE ({response_model.__name__}): NO extra keys allowed; keep nested objects.",
        ]

        visited: set[str] = set()

        def describe_prop(prop: dict) -> str:
            if "$ref" in prop:
                return prop["$ref"].split("/")[-1]
            if "anyOf" in prop:
                parts = [
                    "null" if option.get("type") == "null" else describe_prop(option)
                    for option in prop["anyOf"]
                ]
                return "|".join(parts)
            if "enum" in prop:
                return "enum"
            prop_type = prop.get("type", "any")
            if prop_type == "array":
                items = prop.get("items", {})
                return f"list[{describe_prop(items)}]"
            return str(prop_type)

        def collect_refs(prop: dict, queue_refs: list[str]) -> None:
            if "$ref" in prop:
                ref_name = prop["$ref"].split("/")[-1]
                if ref_name not in visited and ref_name not in queue_refs:
                    queue_refs.append(ref_name)
            for option in prop.get("anyOf", []):
                collect_refs(option, queue_refs)
            if prop.get("type") == "array" and isinstance(prop.get("items"), dict):
                collect_refs(prop["items"], queue_refs)

        def format_object(name: str, obj_schema: dict, queue_refs: list[str]) -> None:
            props = obj_schema.get("properties", {})
            field_specs = []
            for key, prop in props.items():
                field_specs.append(f"{key}({describe_prop(prop)})")
                collect_refs(prop, queue_refs)
            lines.append(f"- {name}: {', '.join(field_specs)}")

        queue_refs: list[str] = []
        visited.add(response_model.__name__)
        format_object(response_model.__name__, schema, queue_refs)

        while queue_refs:
            ref_name = queue_refs.pop(0)
            if ref_name in visited or ref_name not in defs:
                continue
            visited.add(ref_name)
            format_object(ref_name, defs[ref_name], queue_refs)

        return "\n".join(lines)

    @classmethod
    def _enforce_strict_schema_node(cls, node: object) -> None:
        if isinstance(node, dict):
            props = node.get("properties")
            if isinstance(props, dict):
                node["required"] = list(props.keys())
                node["additionalProperties"] = False
            for value in node.values():
                cls._enforce_strict_schema_node(value)
        elif isinstance(node, list):
            for item in node:
                cls._enforce_strict_schema_node(item)

    @classmethod
    def _prepare_strict_json_schema(
        cls,
        response_model: type[BaseModel],
    ) -> dict:
        """
        Return a Groq strict=True compatible JSON Schema where every object node
        requires all of its declared properties and forbids extra properties.
        """
        schema = response_model.model_json_schema()
        cls._enforce_strict_schema_node(schema)
        return schema

    def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        max_completion_tokens: int = 4000,
    ) -> T:
        schema = self._prepare_strict_json_schema(response_model)

        last_error: Exception | None = None

        # Strict schema is the primary mode. JSON Object Mode is
        # attempted only when Groq rejects the strict schema itself.
        use_json_object_fallback = False
        schema_attempt = 1
        rate_limit_retries = 0
        max_rate_limit_retries = getattr(self, "max_rate_limit_retries", 6)

        while True:
            current_prompt = prompt

            if schema_attempt > 1 or use_json_object_fallback:
                schema_guide_block = (
                    f"\n{self._build_compact_schema_guide(response_model)}\n"
                    if use_json_object_fallback
                    else ""
                )
                current_prompt = (
                    "Return ONLY valid JSON matching the required schema. "
                    "Do not include Markdown or explanations.\n"
                    f"{schema_guide_block}\n"
                    f"Original task:\n{prompt}"
                )

            messages = []
            if use_json_object_fallback:
                messages.append(
                    {
                        "role": "system",
                        "content": (
                            "Respond ONLY with valid JSON matching the requested "
                            "nested schema. Do not include any text outside JSON."
                        ),
                    }
                )
            messages.append(
                {
                    "role": "user",
                    "content": current_prompt,
                }
            )

            limiter = self._get_tpm_limiter()
            reservation_id: str | None = None
            if limiter is not None:
                est_tokens = limiter.estimate_tokens(
                    messages,
                    max_completion_tokens,
                )
                reservation_id, _ = limiter.acquire_slot(est_tokens)

            try:
                response = (
                    self.client.chat.completions.create(
                        model=self.model,
                        messages=messages,
                        response_format=(
                            {"type": "json_object"}
                            if use_json_object_fallback
                            else {
                                "type": "json_schema",
                                "json_schema": {
                                    "name": response_model.__name__,
                                    "schema": schema,
                                    "strict": True,
                                },
                            }
                        ),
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

                if limiter is not None and reservation_id is not None:
                    if prompt_tokens is not None or completion_tokens is not None:
                        limiter.reconcile(
                            reservation_id,
                            (prompt_tokens or 0) + (completion_tokens or 0),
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
                if limiter is not None and reservation_id is not None:
                    limiter.reconcile(reservation_id, None)
                last_error = exc
                rate_limit_retries += 1

                # Diagnostic only: expose the provider's actual
                # rate-limit message without printing credentials.
                detail = str(exc)[:1200]
                print(
                    "[Groq rate-limit diagnostic] "
                    f"rate_limit_attempt={rate_limit_retries}/{max_rate_limit_retries}, "
                    f"schema_attempt={schema_attempt}/{self.max_attempts}, "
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

                if rate_limit_retries >= max_rate_limit_retries:
                    raise RuntimeError(
                        "Groq rate limit or quota reached "
                        f"after {max_rate_limit_retries} rate-limit attempts. "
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
                continue

            except BadRequestError as exc:
                if limiter is not None and reservation_id is not None:
                    limiter.reconcile(reservation_id, None)
                last_error = exc

                error_text = str(exc)
                body_detail = getattr(exc, "body", None)
                diagnostic = (
                    f"{error_text[:1000]} | body={body_detail}"
                    if body_detail
                    else error_text[:1200]
                )

                if "json_validate_failed" not in error_text:
                    print(
                        "[Groq bad-request diagnostic] "
                        f"model={self.model}, "
                        f"response_model={response_model.__name__}, "
                        f"mode={'json_object' if use_json_object_fallback else 'json_schema'}, "
                        f"error={diagnostic[:1200]}"
                    )
                    if use_json_object_fallback:
                        raise RuntimeError(
                            "Groq rejected JSON Object Mode request. "
                            f"Provider error: {diagnostic[:1200]}"
                        ) from exc
                    raise

                # Do not repeat an identical strict-schema request.
                # Switch to JSON Object Mode once without consuming schema_attempt.
                if not use_json_object_fallback:
                    use_json_object_fallback = True

                    print(
                        "[Groq structured-output fallback] "
                        "Strict JSON Schema was rejected. "
                        "Switching to JSON Object Mode; "
                        "Pydantic validation remains mandatory. "
                        f"Provider error: {diagnostic[:600]}"
                    )

                    continue

                print(
                    "[Groq structured-output error] "
                    f"model={self.model}, "
                    f"response_model={response_model.__name__}, "
                    f"mode=json_object, "
                    f"error={diagnostic[:1200]}"
                )
                # The fallback was also rejected. Stop safely.
                raise RuntimeError(
                    "Groq rejected both strict JSON Schema "
                    "and JSON Object Mode. "
                    f"Provider error: {diagnostic[:1200]}"
                ) from exc

            except ValidationError as exc:
                print(
                    "[Groq validation diagnostic] "
                    f"model={self.model}, "
                    f"response_model={response_model.__name__}, "
                    f"attempt={schema_attempt}/{self.max_attempts}"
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
                    f"attempt={schema_attempt}/{self.max_attempts}, "
                    f"error={exc.msg}, "
                    f"position={exc.pos}"
                )

                last_error = exc

                if schema_attempt >= self.max_attempts:
                    raise

                time.sleep(0.5 * schema_attempt)
                schema_attempt += 1

            except ValueError as exc:
                print(
                    "[Groq value diagnostic] "
                    f"attempt={schema_attempt}/{self.max_attempts}, "
                    f"type={type(exc).__name__}, "
                    f"error={str(exc)[:500]}"
                )

                last_error = exc

                if schema_attempt >= self.max_attempts:
                    raise

                time.sleep(0.5 * schema_attempt)
                schema_attempt += 1