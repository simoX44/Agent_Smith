import json
import sys
from agent.models import MBPPTaskInput
from tools.run_test import run_test
from fastmcp import FastMCP
import argparse
from typing import Any
from pydantic import BaseModel

mcp = FastMCP("Agent-smith")

class Mmouis(BaseModel):
    a: int
    b: int

class MBPPTool:
    """Bind the MBPP test tool to one validated task."""
    def __init__(self, task_input: MBPPTaskInput) -> None:
        """Store the task used for candidate evaluation."""
        self.task_input = task_input

    def run_tests(self, solution: str) -> dict[str, Any]:
        """Return test feedback for the candidate Python source."""
        return run_test(solution, self.task_input)

    def test(self) -> Mmouis:
        """Return a test result for the candidate Python source."""
        return Mmouis(a=1, b=2)
    
    def add(self, a, b) -> int:
        """Return the sum of two integers."""
        return a + b

def main() -> None:

    """Load the task and serve MBPP tools, resources, and prompts."""
    parser = argparse.ArgumentParser(description="MBPP MCP server")
    parser.add_argument("input_file")
    parser.add_argument(
        "--transport",
        choices=("stdio", "http"),
        default="stdio",
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)

    args = parser.parse_args()
    input_file = args.input_file 
    
    try:
        with open(input_file, 'r') as f:
            task = json.load(f)

        task_input = MBPPTaskInput(**task)

    except Exception as e:
        print(f"Error reading or parsing input file: {e}", file=sys.stderr)
        sys.exit(1)
    
    tool = MBPPTool(task_input) 

    mcp.add_tool(tool.run_tests)
    mcp.add_tool(tool.test)
    mcp.add_tool(tool.add)

    @mcp.resource("mbpp://task", mime_type="application/json")
    def task_resource() -> str:
        """Return the current MBPP task as JSON."""
        return task_input.model_dump_json()

    @mcp.prompt()
    def mbpp_guidance(task_description: str) -> str:
        """Return instructions for solving and submitting an MBPP task."""
        return (
            f"Task: {task_description}\n"
            "Write a Python solution matching the required function signature.\n"
            "Call run_tests(solution=your_code) and inspect the result.\n"
            "Revise the solution when tests fail.\n"
            "Submit the solution source with final_answer(your_code)."
        )

    if args.transport == "stdio":
        mcp.run(transport="stdio",
                show_banner=False)
    else:
        mcp.run(
            transport="http",
            host=args.host,
            port=args.port,
            path="/mcp",
            show_banner=False
        )




if __name__ == "__main__":
    main()
