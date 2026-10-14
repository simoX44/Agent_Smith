# from google import genai
# from google.genai.errors import APIError
from openai import OpenAI, RateLimitError, APIStatusError
from .parsing import get_api_key


class ProviderException(Exception):
	pass


class Provider:
	def __init__(self, model_name: str, url: str, api_keys: list[str]):
		self.model_name = model_name
		self.url = url
		self.api_keys = api_keys

	def answer(self, prompt: str) -> str:
		"""Answer to the prompt"""
		pass

	def update_client(self) -> None:
		"""update the client API key.
		Used when we reach the limit of the current api key"""
		pass


class OpenAiCompatibleProvider(Provider):
	def __init__(self, model_name: str, url: str, api_keys: list[str]):
		super().__init__(model_name, url, api_keys)
		self.update_client()

	def answer(self, prompt: str) -> str:
		"""Answer to the prompt"""

		max_retries = 3
		for _ in range(max_retries):
			try:
				response = self.client.chat.completions.create(
					model=self.model_name,
					messages=[
						{
							"role": "user",
							"content": prompt
						}
					]
				)
				return response.choices[0].message.content
			except RateLimitError:
				print(f"Reached API key limit, switching to next "
		              "available key")
				self.update_client()
			except APIStatusError:
				print(f"API key problem error, switching to next "
		              "available key")
				self.update_client()

	def update_client(self) -> None:
		"""update the client API key.
		Used when we reach the limit of the current api key"""

		if not self.api_keys:
			raise ProviderException("No more valid API keys left")
		else:
			self.client = OpenAI(api_key=self.api_keys[0], base_url=self.url)
			self.api_keys.pop()


# class GoogleAiStudioProvider(Provider):
# 	def __init__(self, model_name: str, url: str, api_keys: list[str]):
# 		super().__init__(model_name, url, api_keys)
# 		self.update_client()

# 	def answer(self, prompt: str) -> str:
# 		"""Answer to the prompt"""

# 		max_retries = 3
# 		for _ in range(max_retries):
# 			try:
# 				response = self.client.models.generate_content(
# 					model=self.model_name,
# 					contents={"text": prompt}
# 				)
# 				return response.text
# 			except APIError as e:
# 				if e.code == 429:
# 					self.update_client()
# 				else:
# 					raise e

# 	def update_client(self) -> None:
# 		"""update the client API key. Used when we
# 		reach the limit of the current api key"""

# 		if not self.api_keys:
# 			raise ProviderException("No more valid API keys left")
# 		else:
# 			self.client = genai.Client(api_key=self.api_keys[0])
# 			self.api_keys.pop()


def get_provider(model_name: str, url: str) -> Provider:
	"""Return the right provider based on the name found in the url"""
	# name = get_provider_name(url)
	api_keys = get_api_key(url)

	# google provider is handled btw
	# if name == "google":
	# 	return GoogleAiStudioProvider(model_name, url, api_keys)

	return OpenAiCompatibleProvider(model_name, url, api_keys)
