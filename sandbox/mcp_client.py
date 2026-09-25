import subprocess
from typing import Any
import json

class MCPClient:
    def __init__(self, command: str) -> None:
        self.command: str = command
        self.prosess: subprocess.Popen[str] | None = None
        self.next_id: int = 0 

    def start(self) -> None:
        self.prosess = subprocess.Popen(
            self.command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            shell=True,
            text=True
            )
    
    def send_request(self, method: str, params: dict[str, Any] | None) -> dict[str, Any]:
        
        self.next_id += 1
        msg_id = str(self.next_id)
        
        if self.prosess is None:
            raise Exception("MCP Client Process not started")

        request: dict[str, Any] = {
            "jsonrpc": "2.0",
            "id": msg_id,
            "method": method
        }
        
        if params is not None:
            request["params"] = params

        if self.prosess.stdin is None:
            raise Exception("Process stdin is not available")

        request_str = json.dumps(request) + "\n"
        self.prosess.stdin.write(request_str)
        self.prosess.stdin.flush()

        if self.prosess.stdout is None:
            raise Exception("Process stdout is not available")

        response_line = self.prosess.stdout.readline()
        if not response_line:
            server_stderr = ""
            if self.prosess.stderr is not None:
                server_stderr = self.prosess.stderr.read()
            raise Exception(f"No response from MCP server. Server stderr: {server_stderr}")

        response = json.loads(response_line)

        return response


    def list_tools(self) -> list[dict[str, Any]]:
        response = self.send_request("tools/list", None)
        return response["result"]["tools"]


    def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:

        params = {
            "name": tool_name,
            "arguments": arguments
        }

        return self.send_request(f"tools/call", params)



# if __name__ == "__main__":
#     client = MCPClient(
#         "uv run python mcp_tools_mbpp.py task.json"
#     )
#
#     client.start()
#
#     response = client.send_request(
#         method="tools/list",
#         params=None,
#     )
#
#     print(response)
#
#     response2 = client.call_tool(
#         "run_tests",
#         {
#             "solution": """
# def count_no_of_ways(n, k):
#     return 0
# """
#         },
#     )
#     print("--------------------\n")
#     print(response2)

