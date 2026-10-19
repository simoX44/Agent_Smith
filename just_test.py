from fastmcp import FastMCP



mcp = FastMCP("test-mcp")


def test_tool(x: int) -> int:
    """A simple tool that increments the input by 1."""
    return x + 1

def main() -> None:

    mcp.add_tool(test_tool)
    
    @mcp.resource("test://resource", mime_type="text/plain")
    def test_resource() -> str:
        return "This is a test resource."

    @mcp.prompt()
    def test_prompt(input_text: str) -> str:
        return f"Echo: {input_text}"


    mcp.run(transport="stdio")



if __name__ == "__main__":
    main()
