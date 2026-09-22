import json
import sys
from agent.models import MBPPTaskInput
from tools.run_test import run_test


def send_response(message_id: str, result: dict) -> None:
    response = {
        "jsonrpc": "2.0",
        "id": message_id,
        "result": result
    }
    print(json.dumps(response))
    sys.stdout.flush()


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
        print(f"Error reading or parsing input file: {e}")
        sys.exit(1)

    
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
            solution_code = arguments.get("solution", "")

            if not solution_code:
                send_response(msg_id, {"error": "No solution code provided"})
                continue

            test_results = run_test(solution_code, task_input)

            send_response(msg_id, test_results)



if __name__ == "__main__":
    main()
