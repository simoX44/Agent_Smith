from fastmcp import FastMCP
from typing import Dict, Any, List
from aaliouan_swebench_unfinished.docker_manager import DockerManager
from agent_mbpp.models import MBPPTaskInput
import argparse
import asyncio
import sys

mcp = FastMCP("Agent Smith: MBPP Tools")


class MBPPTools:
    def __init__(self, task: MBPPTaskInput = None) -> None:
        self.task = task

    def run_tests(self, code: str) -> Dict[str, Any]:
        container = DockerManager("python:3.11-slim", "/")
        tests = self.task.test_list
        lst = []
        for test in tests:
            res = container.exec_command(['python', '-c', f'{code} {test}'])
            print(res, file=sys.stderr)
            lst.append(res)
        return lst

    def hello_world(self) -> str:
        """Return a simple greeting."""
        return "Hello, World!"



def main():
    parser = argparse.ArgumentParser(description="MBPP MCP server")
    parser.add_argument("task_file")
    parser.add_argument("--transport", choices=("stdio", "http"), default="stdio")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    if args.transport == "http":
        # IN FastMCP HTTP == STREAMABLE-HTTP
        mcp.run(transport="http",
                host=args.host,
                port=args.port,
                show_banner=False)
    else:
        mcp.run(show_banner=False)


if __name__ == "__main__":
    try:
        main()
    except asyncio.exceptions.CancelledError:
        pass
