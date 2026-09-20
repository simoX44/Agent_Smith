from typing import Any, Dict, Optional
from itertools import cycle
import os
from openai import OpenAI, RateLimitError



class LLMProvider:

    def __init__(self, model_name: str, provider_url: str) -> None:
        self.model_name = model_name
        self.provider_url = provider_url

        self.api_keys_loaded = {
            name: key for name,key in os.environ.items() if name.startswith("API_KEY_")
        }
        if not self.api_keys_loaded:
            raise ValueError("No API keys found in environment variables. Please set at least one API_KEY_XXX variable.")
        self.all_api_keys = cycle(self.api_keys_loaded.items())
        self.api_key = None


    def complete(self, messages: list, tools: Optional[list] = None) -> Dict[str, Any]:
        

        for attempt in range(len(self.api_keys_loaded) + 1):
            self.api_key = next(self.all_api_keys)[1]
            client = OpenAI(api_key=self.api_key, base_url=self.provider_url)
            try:

                kwargs = {"model": self.model_name, "messages": messages}
                if tools:
                    kwargs["tools"] = tools

                response = client.chat.completions.create(**kwargs)
                
                message = response.choices[0].message
                return {
                    "content": message.content or "",
                    "tool_calls": message.tool_calls,
                    "input_tokens": response.usage.prompt_tokens,
                    "output_tokens": response.usage.completion_tokens,
                    "model_name": response.model,
                    "api_url": self.provider_url,
                }
            except RateLimitError:
                print(f"Rate limit hit, rotating key (attempt {attempt + 1})")
                continue

        return {}
