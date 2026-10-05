import argparse
from pydantic import BaseModel, Field


class Args(BaseModel):
    task_file: str = Field(..., description="Path to task.json")
    output: str = Field(..., description="Path to write solution.json")
    model_name: str = Field(..., description="Model identifier, e.g. 'qwen/qwen3-235b'")
    provider_url: str = Field(..., description="Base URL of the LLM API")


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
