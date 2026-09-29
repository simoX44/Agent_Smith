from sandbox.mcp_client import MCPClient


client = MCPClient(
    "uv run mcp_tools_mbpp.py task.json"
)

try:
    client.start()
    print("CONNECTED")

    tools = client.list_tools()
    print("TOOLS:", tools)

    result = client.call_tool(
        "run_tests",
        {"solution": "pass"},
    )
    print("\n------------------------------\n")
    print("RESULT:", result)

finally:
    client.stop()
    print("STOPPED")
