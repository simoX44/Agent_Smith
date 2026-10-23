import argparse
import json
import os
from pydantic import BaseModel, Field, model_validator
from typing_extensions import Self
from typing import List
from dotenv import load_dotenv
from agent_mbpp.error import ParsingError
from agent_mbpp.models import MBPPTaskInput


class Args(BaseModel):
    task_file: str = Field(..., description="Path to task.json")
    output: str = Field(..., description="Path to write solution.json")
    model_name: str = Field(..., description="Model identifier")
    provider_url: str = Field(..., description="Base URL of the LLM API")

    @model_validator(mode="after")
    def validate_args(self) -> Self:
        # Validate that all arguments are provided and non-empty,
        # and that the task file is a valid JSON.
        if self.task_file.strip() == "":
            raise ParsingError("Task file path cannot be empty.")
        if self.output.strip() == "":
            raise ParsingError("output file path cannot be empty.")
        if self.model_name.strip() == "":
            raise ParsingError("model name cannot be empty.")
        if self.provider_url.strip() == "":
            raise ParsingError("provider URL cannot be empty.")
        try:
            with open(self.task_file, "r") as f:
                json.load(f)
            if not self.output.endswith(".json"):
                raise ParsingError(f"Output file '{self.task_file}' is not a JSON.")
            if self.provider_url.strip() == "":
                raise ParsingError("Provider URL cannot be empty.")
            return self
        except FileNotFoundError:
            raise ParsingError(f"Task file '{self.task_file}' not found.")
        except json.JSONDecodeError:
            raise ParsingError(f"Task file '{self.task_file}' is not a valid JSON.")


def get_args() -> Args:
    """Parse command-line arguments and return an Args instance."""

    def _build_parser() -> argparse.ArgumentParser:
        """Builds the argument parser for command-line arguments."""
        parser = argparse.ArgumentParser(description="MBPP solving agent")
        parser.add_argument("--task-file",
                            required=True,
                            help="Path to task.json")
        parser.add_argument("--output",
                            required=True,
                            help="Path to write solution.json")
        parser.add_argument("--model-name",
                            required=True,
                            help="Model identifier, e.g. 'qwen/qwen3-235b'")
        parser.add_argument("--provider-url",
                            required=True,
                            help="Base URL of the LLM API")
        connection = parser.add_mutually_exclusive_group()
        connection.add_argument("--mcp-stdio")
        connection.add_argument("--mcp-server")

        return parser

    parser = _build_parser()
    args = parser.parse_args()
    return Args(**vars(args))


def get_supported_providers() -> dict:
    """Get supported providers from providers.json"""
    try:
        with open("providers.json", "r") as f:
            data = json.load(f)
        return data
    except FileNotFoundError:
        raise ParsingError("providers.json file not found.")
    except json.JSONDecodeError:
        raise ParsingError("Error decoding providers.json file.")


def get_api_keys(provider_url: str) -> List[str]:
    """Retrieve API keys for the provider from environment variables."""
    providers = get_supported_providers()
    if not load_dotenv():
        raise ParsingError(".env file is empty or .env is disabled")
    env_var_name = ""
    for provider_name, api_url in providers.items():
        if api_url == provider_url:
            env_var_name = f"{provider_name.upper()}_API_KEY"
            break
    if not env_var_name:
        raise ParsingError(f"Provider URL '{provider_url}' is not supported.")
    value = os.environ.get(env_var_name)
    if value is None:
        raise ParsingError("Environment variable " f"'{env_var_name}' not found.")
    lst = [key.strip() for key in value.split(",") if key.strip()] if value else []
    if not lst:
        raise ParsingError(
            "No API keys found for provider "
            f"'{provider_name}' in environment"
            f" variable '{env_var_name}'."
        )
    return lst


def load_task(task_file: str) -> MBPPTaskInput:
    """Load the MBPP task from a JSON file."""
    try:
        with open(task_file, "r") as f:
            data = json.load(f)
        return MBPPTaskInput(**data)
    except FileNotFoundError:
        raise ParsingError(f"Task file '{task_file}' not found.")
    except json.JSONDecodeError:
        raise ParsingError(f"Task file '{task_file}' is not a valid JSON.")
    except Exception as e:
        raise ParsingError(f"Error loading task: {str(e)}")
