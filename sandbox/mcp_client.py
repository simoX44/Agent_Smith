import asyncio
import shlex
import threading
from concurrent.futures import Future
from typing import Any

from fastmcp import Client
from fastmcp.client.transports import StdioTransport


class MCPClient:
    def __init__(self, server: str, timeout: float = 30.0, 
                 init_timeout: float = 10.0) -> None:
        
        self.server = server
        self.timeout = timeout
        self.init_timeout = init_timeout

        self.transport = self._build_transport(server)

        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(
            target=self._run_loop,
            daemon=True,
        )

        self.client: Client | None = None
        self.stop_event: asyncio.Event | None = None

        self.start_event = threading.Event()
        self.client_future: Future[None] | None = None

        self.started = False

    def _build_transport(self, server: str) -> Any:
        # HTTP / Streamable HTTP
        if server.startswith(("http://", "https://")):
            return server

        # stdio
        command = shlex.split(server)

        if not command:
            raise ValueError("MCP server command cannot be empty.")

        return StdioTransport(
            command=command[0],
            args=command[1:],
            keep_alive=False,
        )

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    async def _run_client(self) -> None:
        self.stop_event = asyncio.Event()

        async with Client(
            self.transport,
            timeout=self.timeout,
            init_timeout=self.init_timeout,
        ) as client:
            self.client = client

            # Tell synchronous start() that MCP is ready.
            self.start_event.set()

            # Keep Client context alive.
            await self.stop_event.wait()

        self.client = None

    def start(self) -> None:
        if self.started:
            raise RuntimeError("MCP client is already started.")

        self.thread.start()

        self.client_future = asyncio.run_coroutine_threadsafe(
            self._run_client(),
            self.loop,
        )

        # If startup crashes, also wake start().
        self.client_future.add_done_callback(
            lambda _: self.start_event.set()
        )

        self.start_event.wait()

        # If _run_client ended during startup, propagate its error.
        if self.client_future.done():
            self.client_future.result()

        self.started = True

    def list_tools(self) -> list[dict[str, Any]]:
        if self.client is None:
            raise RuntimeError("MCP client is not started.")

        future = asyncio.run_coroutine_threadsafe(
            self.client.list_tools(),
            self.loop,
        )

        tools = future.result(timeout=self.timeout)

        return [
            tool.model_dump()
            for tool in tools
        ]

    def call_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> Any:
        if self.client is None:
            raise RuntimeError("MCP client is not started.")

        future = asyncio.run_coroutine_threadsafe(
            self.client.call_tool(
                tool_name,
                arguments,
                timeout=self.timeout,
            ),
            self.loop,
        )

        result = future.result(timeout=self.timeout + 1)

        # FastMCP gives us the original parsed Python result here.
        if result.data is not None:
            return result.data

        # Generic fallback for MCP servers returning only content blocks.
        return [
            block.model_dump()
            if hasattr(block, "model_dump")
            else block
            for block in result.content
        ]

    def stop(self) -> None:
        if not self.started:
            return

        if self.stop_event is not None:
            self.loop.call_soon_threadsafe(
                self.stop_event.set
            )

        if self.client_future is not None:
            self.client_future.result()

        self.loop.call_soon_threadsafe(
            self.loop.stop
        )

        self.thread.join()
        self.loop.close()

        self.started = False

