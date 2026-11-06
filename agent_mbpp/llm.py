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

MAX_RETRIES = 5  # Maximum number of retries for API requests


class LLM:
    """A class to interact with the OpenAI LLM API, handling multiple API keys and errors."""

    def __init__(self, model_name: str, provider_url: str, api_keys: list[str]):
        self.model_name = model_name
        self.provider_url = provider_url
        self.api_keys = api_keys
        self.active_api_key_index = 0
        self.banned_api_keys = set()
        self.attempts = 0
        self.client = OpenAI(
            api_key=self.api_keys[self.active_api_key_index],
            base_url=provider_url
        )
        # self.__test()

    def send_request(self, messages, max_tokens=400, stop=None):
        self.attempts = 0
        while True:
            try:
                self.attempts += 1
                if self.attempts > MAX_RETRIES:
                    raise LLMError("Rate limit: out of retries") from e
                return self._send_request_internal(messages, max_tokens, stop)
            except RateLimitError as e:
                print(f"{RED}Rate limit error with API key index "
                      f"{self.active_api_key_index}: {e}{RESET}")
                self._rotate_api_key()            # no permanent ban
                if self.attempts % len(self.api_keys) == 0:
                    time.sleep(min(2 ** (self.attempts // len(self.api_keys)), 30))
            except AuthenticationError as e:
                print(f"{RED}Authentication error with API key index "
                      f"{self.active_api_key_index}: {e}{RESET}")
                self._ban_current_key()           # permanent
                self._rotate_api_key()
            except APIConnectionError as e:
                raise LLMError(f"Could not connect: {e.__cause__}") from e
            except OpenAIError as e:
                raise LLMError(f"OpenAI error: {e}") from e

    def _ban_current_key(self) -> None:
        """Ban the current API key and rotate to the next one."""
        self.banned_api_keys.add(self.active_api_key_index)
        if len(self.banned_api_keys) == len(self.api_keys):
            raise LLMError("All API keys have been banned.")
        print(f"{RED}Banned API key index: {self.active_api_key_index}{RESET}")

    def _rotate_api_key(self) -> None:
        """Rotate to the next API key in the list."""
        if not self.api_keys:
            raise LLMError("No API keys available to rotate.")
        if len(self.banned_api_keys) == len(self.api_keys):
            raise LLMError("All API keys have been banned.")
        for _ in range(len(self.api_keys)):
            self.active_api_key_index = (self.active_api_key_index + 1) % len(self.api_keys)
            if self.active_api_key_index not in self.banned_api_keys:
                break
        self.client = OpenAI(
            api_key=self.api_keys[self.active_api_key_index],
            base_url=self.provider_url
        )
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

    def _send_request_internal(self, messages: list[dict],
                               max_tokens: int,
                               stop: list) -> LLMResult:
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
            max_tokens=max_tokens,
            stop=stop,
        )
        print(f"{GREEN}LLM Completion Response:\n{completion}{RESET}", file=sys.stderr)
        end = time.perf_counter()

        choice = completion.choices[0]
        content = choice.message.content
        finish_reason = choice.finish_reason
        input_tokens = completion.usage.prompt_tokens
        output_tokens = completion.usage.completion_tokens
        request_time_ms = (end - start) * 1000  # Convert to milliseconds
        if content is None:
            return LLMResult(
                status=LLMResultStatus.EMPTY_DUE_TO_LENGTH,
                content=None,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                request_time_ms=request_time_ms,
                retries=self.attempts - 1,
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
                retries=self.attempts - 1,
                finish_reason=finish_reason,
                raw_error=None,
            )

        return LLMResult(
            status=LLMResultStatus.OK,
            content=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            request_time_ms=request_time_ms,
            retries=self.attempts - 1,
            finish_reason=finish_reason,
            raw_error=None,
        )