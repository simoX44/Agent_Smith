import json
import sys
from agent.models import MBPPTaskInput
from tools.run_test import run_test
import inspect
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
        print(f"qeustionError reading or parsing input file: {e}", file=sys.stderr)
        sys.exit(1)

    tool = MBPPTool(task_input)
    tools = {
        "run_tests": tool.run_tests
    }
    
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue

        try:
            message = json.loads(line)
        except json.JSONDecodeError as e:
            continue

        msg_id = message.get("id")
        method = message.get("method")

        if method == "tools/list":
            send_response(msg_id, {
                
                "tools": [
                    {
                        "name": "run_tests",
                        "description": "Run the MBPP tests against the solution code",
                        "inputSchema": {
                            "type": "object",
                            "properties": {
                                "solution": {
                                    "type": "string",
                                    "description": "Python solution code to test"
                                }
                            },
                            "required": ["solution"]
                        }
                    }
                ]
            })

        elif method == "tools/call":
            params = message.get("params", {})
            tool_name = params.get("name")
            arguments = params.get("arguments", {})

            function = tools.get(tool_name)

            if function is None:
                send_response(msg_id, {"error": f"Tool '{tool_name}' not found"})
                continue
            try:
                inspect.signature(function).bind(**arguments)
            except TypeError as e:
                send_response(msg_id, {"error": f"Invalid arguments: {e}"})
                continue
            
            try:
                result = function(**arguments)
            
            except Exception as e:
                send_response(msg_id,
                              {f"Error": f"executing tool '{tool_name}'"
                              f"{type(e).__name__}: {e}"})
                continue

            send_response(msg_id, result) 



if __name__ == "__main__":
    main()
