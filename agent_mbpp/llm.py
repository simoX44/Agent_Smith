from openai import OpenAI, BadRequestError
from enum import Enum, auto
from dataclasses import dataclass
from .error import LLMError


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
                 provider_url: str,
                 api_key: str):
        self.model_name = model_name
        self.provider_url = provider_url
        self.client = OpenAI(base_url=provider_url,
                             api_key=api_key)
        self.test()

    def test(self) -> None:
        try:
            lst = self.client.models.list()
            if not any(model.id == self.model_name for model in lst.data):
                raise LLMError(f"Model {self.model_name} not found in "
                               f"provider {self.provider_url}.")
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
                raise LLMError("No content returned in the completion response.")
            msg = completion.choices[0].message.content
            print(f"The provider, model and apikey are working."
                  f"\nTest completion: {msg}")
        except BadRequestError as e:
            raise LLMError(f"Error occurred while testing the model: {e}")
