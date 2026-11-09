from openai import (OpenAI, APIStatusError, AuthenticationError,
                    APIConnectionError, OpenAIError, RateLimitError)
from agent.error import LLMError, handle_openai_errors
from agent.models import LLMResult, LLMResultStatus
from agent import get_api_keys
import time
import sys
from collections import deque
import tiktoken


class LLM:
    def __init__(self, model_name: str, provider_url: str, api_keys: list[str],
                 max_input_tokens, max_output_tokens):
        self.model_name = model_name
        self.provider_url = provider_url
        self.api_keys = deque(api_keys)
        self.client = OpenAI(
            api_key=self.api_keys[0], base_url=provider_url
        )
        # the tokenizer that is the closest
        # to other models tokenizer
        self.encoder = tiktoken.get_encoding("cl100k_base")

        # either harcoding them here or giving them as parameter of __init__
        self.max_input_tokens = max_input_tokens
        self.max_output_tokens = max_output_tokens
        # self.__test()

    def rotate_api_key(self, error: str) -> None:
        """Rotate to the next API key in the list."""

        if self.api_keys:
            key = self.api_keys.popleft()
            self.client.api_key = key
            print(f"Rotated to next API key")
        else:
            raise LLMError(
                "All API keys have been exhausted or failed. "
                "Please check your API keys.\n"
                f"Last error: {error}"
            )

    def verify_token_limits(self, message: list[dict]):
        """
        Estimate if we reached or not the
        input and output tokens limit,
        """

        # A security of 15% because the tokenizer
        # can be unaccurate based on the model
        security = 15 / 100
        text = "".join([val for i in message for val in i.values()])

        estimation = len(self.encoder.encode(text))
        estimation = estimation + int(estimation * security)

        if estimation >= self.max_input_tokens:
            raise LLMError("Max input token reached")

        if self.max_output_tokens <= 0:
            raise LLMError("Not enought output tokens remaining")

    def update_max_output_tokens(self, tokens_outputed: int):
        """Update the max output tokens limit"""
        self.max_output_tokens -= tokens_outputed

    def send_request(self, messages: list[dict],
                     reasoning: str | None = None) -> LLMResult:
        """Send a request to the LLM and handle errors.
        Args:
            messages (list[dict]): The messages to send to the LLM.
            max_tokens (int): The maximum number of tokens to generate in the response.
        Returns:
            LLMResult: The result of the LLM request, including status, content, and token usage.
        Raises:
            LLMError: If an error occurs during the request.
        """

        max_retries = 5
        self.verify_token_limits(messages)
        for i in range(max_retries):
            try:
                start = time.perf_counter()
                completion = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=messages,
                    # limit the output tokens
                    max_tokens=min(self.max_output_tokens, 2048),
                    reasoning_effort=reasoning,
                    stop=["<end_code>"]
                )
                end = time.perf_counter()

                # Rare, but possible.
                # in case of completion.choices = None or empty
                if not completion.choices:
                    print("No response from the model, retrying",
                          file=sys.stderr)
                    continue

                choice = completion.choices[0]
                content = choice.message.content
                finish_reason = choice.finish_reason
                input_tokens = completion.usage.prompt_tokens
                output_tokens = completion.usage.completion_tokens
                request_time_ms = end - start
                if reasoning and hasattr(choice.message, "reasoning"):
                    thought = choice.message.reasoning
                else:
                    thought = None

                if not content:
                    print("empty response. Retrying...", file=sys.stderr)
                    continue

                self.update_max_output_tokens(output_tokens)

                if content is None:
                    return LLMResult(
                        status=LLMResultStatus.EMPTY_DUE_TO_LENGTH,
                        content=None,
                        input_tokens=input_tokens,
                        output_tokens=output_tokens,
                        request_time_ms=request_time_ms,
                        finish_reason=finish_reason,
                        raw_error=None,
                        retries=i,
                        thought=thought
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
                        retries=i,
                        thought=thought
                    )

                return LLMResult(
                    status=LLMResultStatus.OK,
                    content=content,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    request_time_ms=request_time_ms,
                    finish_reason=finish_reason,
                    raw_error=None,
                    retries=i,
                    thought=thought
                )

            except AuthenticationError as e:
                print("Authentication failed with the api key.\n"
                      "Switching to next available key.")
                print(e.message)
                self.rotate_api_key(e.message)
            
            except APIConnectionError as e:
                print(f"Could not connect to OpenAI: {e.__cause__}\n"
                      "Trying next available key")
                self.rotate_api_key(e.message)

            except RateLimitError as e:
                print(f"Reached API key limit, switching to next "
                      "available key")
                print("rate limit:  ", e.message)
                self.rotate_api_key(e.message)

            except APIStatusError as e:
                print(f"API key problem error, switching to next "
                      "available key")
                print("api status:  ", e.message)
                self.rotate_api_key(e.message)

            except OpenAIError as e:
                # Catch-all for any other OpenAI-specific error
                print(f"An OpenAI error occurred: {e}\n"
                      "Trying next available key")
                self.rotate_api_key("Error with openai connection")

            except KeyboardInterrupt:
                raise LLMError("Model's generation have been interrupted")

        raise LLMError(f"LLM didn't response after {max_retries} tries")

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


def get_provider(model_name: str, url: str,
                 max_input_tokens: int,
                 max_output_tokens: int) -> LLM:
    """Return the right provider based on the name found in the url"""
    api_keys = get_api_keys(url)

    return LLM(model_name, url,
               api_keys,
               max_input_tokens,
               max_output_tokens)