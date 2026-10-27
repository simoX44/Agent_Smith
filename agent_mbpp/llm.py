from openai import (OpenAI, RateLimitError, AuthenticationError,
                    APIConnectionError, OpenAIError)
from agent_mbpp.error import LLMError
from agent_mbpp.models import LLMResult, LLMResultStatus
import time
import sys

RED = "\033[91m"
GREEN = "\033[92m"
MAGENTA = "\033[95m"
RESET = "\033[0m"


class LLM:
    """A class to interact with the OpenAI LLM API, handling multiple API keys and errors."""

    def __init__(self, model_name: str, provider_url: str, api_keys: list[str]):
        self.model_name = model_name
        self.provider_url = provider_url
        self.api_keys = api_keys
        self.active_api_key_index = 0
        self.failed_api_keys = set()
        self.retries = 0
        self.client = OpenAI(
            api_key=self.api_keys[self.active_api_key_index],
            base_url=provider_url
        )
        self.__test()

    def send_request(self, messages: list[dict], max_tokens: int = 200) -> LLMResult:
        """Send a request to the LLM and handle errors.
        Args:
            messages (list[dict]): The messages to send to the LLM.
            max_tokens (int): The maximum number of tokens to generate in the response.
        Returns:
            LLMResult: The result of the LLM request, including status, content, and token usage.
        Raises:
            LLMError: If an error occurs during the request.
        """
        try:
            result: LLMResult = self._send_request_internal(messages,
                                                            max_tokens)
            self._reset_retries()
            return result
        except (RateLimitError, AuthenticationError) as e:
            if isinstance(e, RateLimitError):
                # Check if it's out of credits vs rate limit
                is_quota = "quota" in str(e).lower() or "balance" in str(e).lower()
                msg = "API credits exhausted" if is_quota else "Rate limit exceeded"
                print(f"{RED}{msg}: {e.message}. Rotating API key...{RESET}", file=sys.stderr)
            elif isinstance(e, AuthenticationError):
                print(f"{RED}Authentication failed. Check your API key. Rotating API key...{RESET}", file=sys.stderr)
            self._rotate_api_key()
            return self.send_request(messages, max_tokens)

        except APIConnectionError as e:
            raise LLMError(f"Could not connect to OpenAI: {e.__cause__}") from e

        except OpenAIError as e:
            # Catch-all for any other OpenAI-specific error
            raise LLMError(f"An OpenAI error occurred: {e}") from e

    def _increment_retries(self) -> None:
        """Increment the request count and rotate API key if necessary."""
        self.retries += 1

    def _reset_retries(self) -> None:
        """Reset the request count."""
        self.retries = 0

    def _rotate_api_key(self) -> None:
        """Rotate to the next API key in the list."""
        self.failed_api_keys.add(self.active_api_key_index)
        self.active_api_key_index = (self.active_api_key_index + 1) % len(self.api_keys)
        if self.active_api_key_index in self.failed_api_keys:
            raise LLMError(
                "All API keys have been exhausted or failed. "
                "Please check your API keys."
            )
        self.client.api_key = self.api_keys[self.active_api_key_index]
        self._increment_retries()
        print(f"Rotated to API key index: {self.active_api_key_index}")

    # def handle_openai_errors(self, err: Exception) -> Callable:
    #     """Decorator to handle OpenAI errors and raise LLMError."""
    #     if isinstance(err, RateLimitError):
    #         # Check if it's out of credits vs rate limit
    #         is_quota = "quota" in str(err).lower() or "balance" in str(err).lower()
    #         msg = "API credits exhausted" if is_quota else "Rate limit exceeded"
    #         self._rotate_api_key()
    #         raise LLMError(f"{msg}: {err.message}") from err
    #     if isinstance(err, AuthenticationError):
    #         raise LLMError("Authentication failed. Check your API key.") from err
    #     if isinstance(err, APIConnectionError):
    #         raise LLMError(f"Could not connect to OpenAI: {err.__cause__}") from err
    #     if isinstance(err, OpenAIError):
    #         # Catch-all for any other OpenAI-specific error
    #         raise LLMError(f"An OpenAI error occurred: {err}") from err
    #     raise LLMError(f"An unexpected error occurred: {err}") from err

    def __test(self) -> None:
        try:
            lst = self.client.models.list()
            if not any(model.id == self.model_name for model in lst.data):
                if not lst.data:
                    raise LLMError(f"No models found for provider {self.provider_url}.")
                models_list = sorted([model.id for model in lst.data])
                raise LLMError(
                    f"Model {self.model_name} not found in "
                    f"provider {self.provider_url}."
                    f"\nAvailable models: {models_list}"
                )
            completion = self.client.chat.completions.create(
                model=self.model_name,
                messages=[{"role": "user", "content": "Hello World!"}],
                max_tokens=200,
            )
            if completion.choices[0].message.content is None:
                print(f"Completion for model {self.model_name}: {completion}")
                raise LLMError("No content returned in the " "completion response.")
            msg = completion.choices[0].message.content
            print("Successfully connected to LLM. Test message: " f"{msg}")
        except Exception as e:
            raise LLMError(f"Failed to connect to LLM. Error: {e}") from e

    def _send_request_internal(self, messages: list[dict], max_tokens: int = 200) -> LLMResult:
        """Send a request to the LLM and handle errors.
        Args:
            messages (list[dict]): The messages to send to the LLM.
            max_tokens (int): The maximum number of tokens to generate in the response.
        Returns:
            LLMResult: The result of the LLM request, including status, content, and token usage.
        Raises:
            LLMError: If an error occurs during the request.
        """
        start = time.perf_counter()
        completion = self.client.chat.completions.create(
            model=self.model_name,
            messages=messages,
            max_tokens=max_tokens
        )
        end = time.perf_counter()

        choice = completion.choices[0]
        content = choice.message.content
        finish_reason = choice.finish_reason
        input_tokens = completion.usage.prompt_tokens
        output_tokens = completion.usage.completion_tokens
        request_time_ms = end - start

        if content is None:
            return LLMResult(
                status=LLMResultStatus.EMPTY_DUE_TO_LENGTH,
                content=None,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                request_time_ms=request_time_ms,
                retries=self.retries,
                finish_reason=finish_reason,
                raw_error=None,
            )

        if finish_reason == "length":
            return LLMResult(
                status=LLMResultStatus.TRUNCATED_CONTENT,
                content=content,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                request_time_ms=request_time_ms,
                retries=self.retries,
                finish_reason=finish_reason,
                raw_error=None,
            )

        return LLMResult(
            status=LLMResultStatus.OK,
            content=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            request_time_ms=request_time_ms,
            retries=self.retries,
            finish_reason=finish_reason,
            raw_error=None,
        )