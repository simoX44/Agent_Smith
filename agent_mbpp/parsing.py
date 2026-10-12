import argparse
import json
from pydantic import BaseModel, Field, model_validator
from typing_extensions import Self


class Args(BaseModel):
    task_file: str = Field(...,
                           description="Path to task.json")
    output: str = Field(...,
                        description="Path to write solution.json")
    model_name: str = Field(...,
                            description="Model identifier")
    provider_url: str = Field(...,
                              description="Base URL of the LLM API")

    @model_validator(mode="after")
    def validate_args(self) -> Self:
        try:
            with open(self.task_file, 'r') as f:
                json.load(f)
            if not self.output.endswith('.json'):
                raise ValueError(
                    f"Output file '{self.task_file}' is not a JSON.")
            if self.provider_url.strip() == "":
                raise ValueError("Provider URL cannot be empty.")
            return self
        except FileNotFoundError:
            raise ValueError(
                f"Task file '{self.task_file}' not found.")
        except json.JSONDecodeError:
            raise ValueError(
                f"Task file '{self.task_file}' is not a valid JSON.")


def get_args() -> Args:
    def _build_parser() -> argparse.ArgumentParser:
        parser = argparse.ArgumentParser(description="MBPP solving agent")
        parser.add_argument("--task-file", required=True,
                            help="Path to task.json")
        parser.add_argument("--output", required=True,
                            help="Path to write solution.json")
        parser.add_argument("--model-name", required=True,
                            help="Model identifier, e.g. 'qwen/qwen3-235b'")
        parser.add_argument("--provider-url", required=True,
                            help="Base URL of the LLM API")
        return parser
    parser = _build_parser()
    args = parser.parse_args()
    return Args(**vars(args))
