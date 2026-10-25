from typing import Callable
from openai import OpenAIError, RateLimitError, AuthenticationError, APIConnectionError
from functools import wraps


class AgentError(Exception):
    """Base class for all agent-related errors."""

    pass


class LLMError(AgentError):
    """Base class for LLM-related errors."""

    def __init__(self, message: str):
        super().__init__(f"LLMError: {message}")


class ParsingError(AgentError):
    """Base class for parsing-related errors."""

    def __init__(self, message: str):
        super().__init__(f"ParsingError: {message}")


class SandboxError(AgentError):
    """Base class for sandbox-related errors."""

    def __init__(self, message: str):
        super().__init__(f"SandboxError: {message}")


def handle_openai_errors(func: Callable) -> Callable:
    """Decorator to handle OpenAI errors and raise LLMError."""

    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except RateLimitError as e:
            # Check if it's out of credits vs rate limit
            is_quota = "quota" in str(e).lower() or "balance" in str(e).lower()
            msg = "API credits exhausted" if is_quota else "Rate limit exceeded"
            raise LLMError(f"{msg}: {e.message}") from e

        except AuthenticationError as e:
            raise LLMError("Authentication failed. Check your API key.") from e

        except APIConnectionError as e:
            raise LLMError(f"Could not connect to OpenAI: {e.__cause__}") from e

        except OpenAIError as e:
            # Catch-all for any other OpenAI-specific error
            raise LLMError(f"An OpenAI error occurred: {e}") from e

    return wrapper
