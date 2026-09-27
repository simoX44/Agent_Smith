from sandbox.mcp_client import MCPClient




client = MCPClient("uv run python mcp_tools_mbpp.py task.json")



try:
    client.start()
    print("Client started successfully.")
    print(client.list_tools())
finally:
    client.stop()
    print("Client stopped successfully.")

