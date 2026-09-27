from typing import Any
import shlex
import threading
import asyncio
from mcp import Client, StdioServerParameters



class MCPClient:
    def __init__(self, command: str) -> None:
        self.command: list = shlex.split(command)
        
        if not self.command:
            raise ValueError("Command cannot be empty")
       
        # Initialize the arguments for the MCP client
        self.server_params = StdioServerParameters(
            command=self.command[0],
            args = self.command[1:]
        )
        # clreate event loop object and thread for running the loop
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(
            target=self.loop.run_forever,
            daemon=True
        )
        # create a client object for communicating with the MCP server
        self.start_event = threading.Event()
        # start the thread for running the event loop
        self.thread.start()

    
    async def _run_client(self) -> None:

        self.stop_event = asyncio.Event()
        async with Client(self.server_params) as client:
            self.client = client
            self.ready_event.set()  # Signal that the client is ready
            await self.stop_event.wait()

    def start(self) -> None:
        self.client_future = asyncio.run_coroutine_threadsafe(
            self._run_client(),
            self.loop,
        )

        self.client_future.add_done_callback(
            lambda _: self.start_event.set()
        )

        self.start_event.wait()

        if self.client_future.done():
            self.client_future.result() 

    def stop(self) -> None:
        
        self.loop.call_soon_threadsafe(self.stop_event.set)
        self.client_future.result()

        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join()
    

    def list_tools(self) -> list[dict[str, Any]]:
        future = asyncio.run_coroutine_threadsafe(
            self.client.list_tools(),
            self.loop
        )
        return future.result()

    def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        
        future = asyncio.run_coroutine_threadsafe(
            self.client.call_tool(tool_name, arguments),
            self.loop
        )
        return future.result()
    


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

