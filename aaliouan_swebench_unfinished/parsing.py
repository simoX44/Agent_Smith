from .swebench_input import SWEBenchTaskInput, Args
from pathlib import Path
import argparse
import json
import os
import re


class ParsingError(Exception):
	pass


def parse_task_file(task_file) -> SWEBenchTaskInput:
	with open(task_file, 'r') as file:
		try:
			return SWEBenchTaskInput.model_validate(json.load(file))
		except json.JSONDecodeError as error:
			raise ValueError(f"Invalid json file at line: {error.lineno}, "
			                 f"column: {error.colno}")


def parse_agent_args(program_name: str) -> Args:
	parser = argparse.ArgumentParser(prog=program_name)

	parser.add_argument("--task-file", required=True, type=Path)
	parser.add_argument("--output", required=True ,type=Path)
	parser.add_argument("--model-name", required=True, type=str)
	parser.add_argument("--provider-url", required=True, type=str)
	parser.add_argument("--mcp-server", default="swebench_server.py", type=Path)

	args = parser.parse_args()

	if not args.task_file.is_file():
		parser.error(f"{args.task_file}: file not found!")

	if not args.provider_url.startswith("https://"):
		parser.error(f"Invalid url received: {args.provider_url}")

	return Args(**vars(args))


def parse_server_args(program: str) -> argparse.Namespace:
	"""Parse the server CLI arguments"""

	parser = argparse.ArgumentParser(prog=program)

	parser.add_argument("--task-file", required=True, type=Path)
	parser.add_argument("--transport", default="stdio", type=str)
	parser.add_argument("--host", default="127.0.0.1", type=str)
	parser.add_argument("--port", default="8000", type=int)

	args = parser.parse_args()

	if not args.task_file.is_file():
		parser.error(f"{args.task_file}: file not found!")

	if args.transport not in {"stdio", "http"}:
		parser.error(f"transport need to be 'http' of 'stdio'! received {args.transport}")

	if not re.findall( r"([\d]+\.[\d]+\.[\d]+\.[\d]+)", args.host):
		parser.error(f"host should be a valid ip. Received: {args.host}")

	return args


def get_provider_name(url: str) -> str:
	"""Return the provider name based on the provider url given"""

	available_providers = {
		"https://openrouter.ai/api/v1": "openrouter",
		"https://api.together.ai/v1": "together",
		"https://api.groq.com/openai/v1": "groq",
	}

	name = available_providers.get(url)

	if name is None:
		available = "\n".join(
			[f"{v} --> {k}" for k, v in available_providers.items()]
		)
		raise ParsingError("Invalid provider, should be one of the following: \n\n"
					 	   f'{available}')

	return name


def get_api_key(url: str) -> list[str]:
	"""Return a list of api keys from the .env based on the provider url"""

	provider_name = get_provider_name(url).upper()

	keys = os.getenv(f"{provider_name}_API_KEY")
	if keys:
		parsed_keys = keys.split(", ")
		if not parsed_keys:
			raise ParsingError(f"Error: Wrong .env format: \
					  Api keys should be placed as follow:\n\
					  {provider_name}_API_KEY: \yourapikeyhere, otherapikey")
	else:
		raise ParsingError("No API keys found for this provider: "
		                   f"{provider_name}")

	print(parsed_keys)

	return parsed_keys
