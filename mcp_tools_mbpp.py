from fastmcp import FastMCP
from typing import Dict, Any

mcp = FastMCP("Agent Smith: MBPP Tools")


@mcp.tool()
def run_tests() -> Dict[str, Any]:
    pass


@mcp.tool()
def hello_world() -> None:
    print("Hello world")


if __name__ == "__main__":
    mcp.run(show_banner=False)