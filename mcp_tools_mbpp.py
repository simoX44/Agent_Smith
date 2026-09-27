import json
import sys
from agent.models import MBPPTaskInput
from tools.run_test import run_test
from mcp.server import MCPServer

mcp = MCPServer("Agent Smith MBPP")

def send_response(message_id: str, result: dict) -> None:
    response = {
        "jsonrpc": "2.0",
        "id": message_id,
        "result": result
    }
    print(json.dumps(response))
    sys.stdout.flush()



class MBPPTool:
    def __init__(self, task_input: MBPPTaskInput):
        self.task_input = task_input

    def run_tests(self, solution: str) -> dict:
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
    
    except Exception as e:
        print(f"Error reading or parsing input file: {e}", file=sys.stderr)
        sys.exit(1)

    tool = MBPPTool(task_input)
    mcp.add_tool(tool.run_tests)

    mcp.run(transport="stdio")




if __name__ == "__main__":
    main()
