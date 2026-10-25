from openai import OpenAI
from agent_mbpp.error import LLMError, handle_openai_errors
from agent_mbpp.models import LLMResult, LLMResultStatus
import time


class LLM:

    def __init__(self, model_name: str, provider_url: str, api_keys: list[str]):
        self.model_name = model_name
        self.provider_url = provider_url
        self.api_keys = api_keys
        self.active_api_key_index = 0
        self.failed_api_keys = set()
        self.client = OpenAI(
            api_key=self.api_keys[self.active_api_key_index], base_url=provider_url
        )
        self.__test()

    def rotate_api_key(self) -> None:
        """Rotate to the next API key in the list."""
        self.active_api_key_index = (self.active_api_key_index + 1) % len(self.api_keys)
        if self.active_api_key_index in self.failed_api_keys:
            raise LLMError(
                "All API keys have been exhausted or failed. "
                "Please check your API keys."
            )
        self.client.api_key = self.api_keys[self.active_api_key_index]
        print(f"Rotated to API key index: {self.active_api_key_index}")

    @handle_openai_errors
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
                finish_reason=finish_reason,
                raw_error=None,
            )

        return LLMResult(
            status=LLMResultStatus.OK,
            content=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            request_time_ms=request_time_ms,
            finish_reason=finish_reason,
            raw_error=None,
        )

    @handle_openai_errors
    def __test(self) -> None:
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
