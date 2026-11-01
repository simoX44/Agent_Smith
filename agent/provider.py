from openai import OpenAI, RateLimitError, APIStatusError
from .parsing import get_api_key
from dataclasses import dataclass
from collections import deque
import time


class ProviderException(Exception):
    pass


@dataclass
class ProviderOutput:
    content: str
    input_tokens: int
    output_tokens: int
    retries: int
    request_time_ms: float
    thought: str


class OpenAiCompatibleProvider:
    def __init__(self, model_name: str, url: str, api_keys: list[str]):
        self.model_name = model_name
        self.url = url
        self.api_keys = deque(api_keys)
        self.update_client()

    def answer(self, request: str) -> ProviderOutput:
        """Answer to the prompt"""

        max_retries = 5
        for i in range(max_retries):
            try:
                start = time.perf_counter()
                response = self.client.chat.completions.create(
                    model=self.model_name,
                    messages=request,
                    reasoning_effort='low'
                )
                end = time.perf_counter()

                if not response.choices:
                    print("No response from the model, retrying")
                    continue
                choice = response.choices[0]
                return ProviderOutput(
                    content=choice.message.content,
                    input_tokens=response.usage.prompt_tokens,
                    output_tokens=response.usage.completion_tokens,
                    retries=i,
                    request_time_ms=end - start,
                    thought=choice.message.reasoning
                )

            except RateLimitError as e:
                print(f"Reached API key limit, switching to next "
                      "available key")
                print("rate limit:  ", e.message)
                self.update_client()
            except APIStatusError as e:
                print(f"API key problem error, switching to next "
                      "available key")
                print("api status:  ", e.message)
                self.update_client()

    def update_client(self) -> None:
        """update the client API key.
        Used when we reach the limit of the current api key"""

        if self.api_keys:
            key = self.api_keys.popleft()
            self.client = OpenAI(api_key=key, base_url=self.url)
        else:
            raise ProviderException("No more valid API keys left")

def get_provider(model_name: str, url: str) -> OpenAiCompatibleProvider:
    """Return the right provider based on the name found in the url"""
    api_keys = get_api_key(url)

    return OpenAiCompatibleProvider(model_name, url, api_keys)
