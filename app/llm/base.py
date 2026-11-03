from abc import ABC, abstractmethod
from typing import TypeVar

from pydantic import BaseModel


T = TypeVar(
    "T",
    bound=BaseModel,
)


class LLMProvider(ABC):

    @abstractmethod
    def generate_structured(
        self,
        prompt: str,
        response_model: type[T],
        max_completion_tokens: int = 4000,
    ) -> T:
        raise NotImplementedError