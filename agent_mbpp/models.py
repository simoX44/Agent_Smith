from enum import Enum, auto
from pydantic import BaseModel, Field
from typing import List


class LLMResultStatus(Enum):
    """Enum representing the status of an LLM result."""

    OK = auto()
    EMPTY_DUE_TO_LENGTH = auto()
    TRUNCATED_CONTENT = auto()
    REFUSAL = auto()
    ERROR = auto()


class LLMResult(BaseModel):
    """Result of an LLM call, including status, content, and token usage."""

    status: LLMResultStatus
    content: str | None = Field(default=None)
    input_tokens: int = Field(default=0)
    output_tokens: int = Field(default=0)
    finish_reason: str | None = Field(default=None)
    raw_error: str | None = None


class MBPPTaskInput(BaseModel):
    """Input for MBPP task evaluation."""

    task_id: int
    task_definition: str
    function_definition: str
    test_imports: List[str] = Field(default_factory=list)
    test_list: List[str] = Field(default_factory=list)
