from openai import OpenAI, BadRequestError


class LLMError(Exception):
    """Base class for LLM-related errors."""
    def __init__(self, message: str):
        super().__init__(f"LLMError: {message}")


class LLM:

    def __init__(self,
                 model_name: str,
                 provider_url: str,
                 api_key: str):
        self.model_name = model_name
        self.provider_url = provider_url
        self.client = OpenAI(base_url=provider_url,
                             api_key=api_key)

    def test(self):
        try:
            lst = self.client.models.list()
            if not any(model.id == self.model_name for model in lst.data):
                raise LLMError(f"Model {self.model_name} not found in provider {self.provider_url}.")
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[{"role": "user", "content": "Hello, world!"}],
                max_tokens=10
            )
            print(f"Response from model {self.model_name}: {response}")
            return response.choices[0].message.content
        except BadRequestError as e:
            raise LLMError(f"Error occurred while testing the model: {e}")
