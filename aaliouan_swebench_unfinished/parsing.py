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


def parse_agent_args(program: str) -> argparse.Namespace:
	parser = argparse.ArgumentParser(prog=program)

	parser.add_argument("--task-file", required=True, type=Path)
	parser.add_argument("--output", required=True ,type=Path)
	parser.add_argument("--model-name", required=True, type=str)
	parser.add_argument("--provider-url", required=True, type=str)

	args = parser.parse_args()

	return args


def parse_server_args(program: str) -> argparse.Namespace:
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
	if not url.startswith("https://"):
		raise ParsingError(f"Invalid provider url: {url}")

	available_providers = [
		"openrouter",
		"together",
		"groq",
		"google",
	]

	for i in available_providers:
		if i in url:
			return i

	raise ParsingError("Invalid provider, should be one of the following: "
	                   f"{available_providers}")


def get_api_key(url: str) -> list[str]:
	provider_name = get_provider_name(url)
	api_keys = []
	index = 1

	while True:
		key = os.getenv(f"{provider_name.upper()}_API_KEY_{index}")
		print("importing", key)
		if key is not None:
			api_keys.append(key)
			index += 1
		else:
			break

	if not api_keys:
		raise ParsingError("No API keys found for this provider: "
		                   f"{provider_name}")

	return api_keys


def get_args(program_name: str) -> tuple[SWEBenchTaskInput, Args]:
	args = parse_agent_args(program_name)
	task_input = parse_task_file(args.task_file)

	return (task_input, Args(**vars(args)))