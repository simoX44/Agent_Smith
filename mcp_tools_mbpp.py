from fastmcp import FastMCP
from typing import Dict, Any

server = FastMCP("Agent Smith: MBPP Tools")


@server.tool()
def run_tests() -> Dict[str, Any]:
    print("HELLO Tests")


@server.tool()
def hello_world() -> str:
    return "Hello world"


if __name__ == "__main__":
    server.run(show_banner=False)