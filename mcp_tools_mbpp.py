import json
import sys
from agent.models import MBPPTaskInput
from tools.run_test import run_test
from fastmcp import FastMCP



mcp = FastMCP("Agent-smith")

class MBPPTool:
    def __init__(self, task_input: MBPPTaskInput):
        self.task_input = task_input

    def run_tests(self, solution: str) -> dict:
        """Run the candidate solution against the current MBPP task tests."""
        return run_test(solution, self.task_input)


def main() -> None:

    if len(sys.argv) != 2:
        print("Usage: python mcp_tools_mbpp.py <input_file>")
        sys.exit(1)

    input_file = sys.argv[1]
    
    try:
        with open(input_file, 'r') as f:
            task = json.load(f)

        task_input = MBPPTaskInput(**task)
        
        tool = MBPPTool(task_input) 
        # Add the run_tests tool to the MCP framework to allow the agent to call it
        mcp.add_tool(tool.run_tests)
        
        # Run the server to handle requests from the MCP framework
        mcp.run()

    except Exception as e:
        print(f"Error reading or parsing input file: {e}", file=sys.stderr)
        sys.exit(1)





if __name__ == "__main__":
    main()
