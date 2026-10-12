from openai import OpenAI, BadRequestError
from enum import Enum, auto
from dataclasses import dataclass
from .error import LLMError
import json
import os


class LLMResultStatus(Enum):
    OK = auto()
    EMPTY_DUE_TO_LENGTH = auto()
    TRUNCATED_CONTENT = auto()
    REFUSAL = auto()
    ERROR = auto()


@dataclass
class LLMResult:
    status: LLMResultStatus
    content: str | None
    input_tokens: int
    output_tokens: int
    finish_reason: str | None
    raw_error: str | None = None


class LLM:

    def __init__(self,
                 model_name: str,
                 provider_url: str):
        self.model_name = model_name
        self.provider_url = provider_url
        self.api_keys = self._get_api_keys()
        self.active_api_key_index = 0
        self.failed_api_keys = set()
        self.client = OpenAI(api_key=self.api_keys[self.active_api_key_index],
                             base_url=provider_url)
        self.__test()

    def rotate_api_key(self) -> None:
        """ Rotate to the next API key in the list. """
        self.active_api_key_index = (
            (self.active_api_key_index + 1) % len(self.api_keys))
        if self.active_api_key_index in self.failed_api_keys:
            raise LLMError("All API keys have been exhausted or failed. "
                           "Please check your API keys.")
        self.client.api_key = self.api_keys[self.active_api_key_index]
        print(f"Rotated to API key index: {self.active_api_key_index}")

    def send_request(self,
                     messages: list[dict],
                     max_tokens: int = 200) -> LLMResult:
        """ Send a request to the LLM and handle errors. """
        try:
            completion = self.client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                max_tokens=max_tokens
            )
            choice = completion.choices[0]
            content = choice.message.content
            finish_reason = choice.finish_reason
            input_tokens = completion.usage.prompt_tokens
            output_tokens = completion.usage.completion_tokens

            if content is None:
                return LLMResult(
                    status=LLMResultStatus.EMPTY_DUE_TO_LENGTH,
                    content=None,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    finish_reason=finish_reason,
                    raw_error=None
                )

            if finish_reason == "length":
                return LLMResult(
                    status=LLMResultStatus.TRUNCATED_CONTENT,
                    content=content,
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    finish_reason=finish_reason,
                    raw_error=None
                )

            return LLMResult(
                status=LLMResultStatus.OK,
                content=content,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                finish_reason=finish_reason,
                raw_error=None
            )

        except BadRequestError as e:
            error_message = str(e)
            if "refusal" in error_message.lower():
                return LLMResult(
                    status=LLMResultStatus.REFUSAL,
                    content=None,
                    input_tokens=0,
                    output_tokens=0,
                    finish_reason=None,
                    raw_error=error_message
                )
            else:
                return LLMResult(
                    status=LLMResultStatus.ERROR,
                    content=None,
                    input_tokens=0,
                    output_tokens=0,
                    finish_reason=None,
                    raw_error=error_message
                )

    def __test(self) -> None:
        try:
            lst = self.client.models.list()
            if not any(model.id == self.model_name for model in lst.data):
                if not lst.data:
                    raise LLMError(
                        f"No models found for provider {self.provider_url}.")
                models_list = sorted([model.id for model in lst.data])
                raise LLMError(
                    f"Model {self.model_name} not found in "
                    f"provider {self.provider_url}."
                    f"\nAvailable models: {models_list}")
            completion = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "user",
                     "content": "Hello World!"}
                    ],
                max_tokens=200
            )
            if completion.choices[0].message.content is None:
                print(f"Completion for model {self.model_name}: {completion}")
                raise LLMError("No content returned in the "
                               "completion response.")
            msg = completion.choices[0].message.content
            print(f"The provider, model and apikey are working."
                  f"\nTest completion: {msg}")
        except BadRequestError as e:
            raise LLMError(f"Error occurred while testing the model: {e}")

    def _get_api_keys(self) -> str:
        """ Retrieve API keys for the provider from environment variables. """
        try:
            with open("providers.json", "r") as f:
                providers_data = json.load(f)
                for provider_name, api_url in providers_data.items():
                    if api_url == self.provider_url:
                        env_var_name = f"{provider_name.upper()}_API_KEY"
                        value = os.environ.get(env_var_name)
                        if value is None:
                            raise LLMError("Environment variable "
                                           f"'{env_var_name}' not found.")
                        lst = [key.strip() for key in value.split(",")
                               if key.strip()] if value else []
                        if not lst:
                            raise LLMError("No API keys found for provider "
                                           f"'{provider_name}' in environment"
                                           f" variable '{env_var_name}'.")
                        return lst
            raise LLMError(f"No provider found for URL: {self.provider_url}")
        except FileNotFoundError:
            raise LLMError("providers.json file not found.")
        except json.JSONDecodeError:
            raise LLMError("Error decoding providers.json file.")
