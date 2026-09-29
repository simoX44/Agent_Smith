import argparse
from sandbox.config import SandboxConfig
from sandbox.sandbox import Sandbox
import json
import sys
from sandbox.mcp_client import MCPClient
from multiprocessing.connection import Connection
from multiprocessing import Process, Pipe
import os

def read_config(config_file: str) -> SandboxConfig:
    """Read the configuration file and return a SandboxConfig object."""
    
    try:
        with open(config_file, "r") as f:
            config_data = json.load(f)
            return SandboxConfig(**config_data)
    except Exception as e:
        raise ValueError(f"Error reading configuration file: {e}")

def run_sandbox(
    sandbox: Sandbox,
    code: str,
    connection: Connection
) -> None:
    #print(f"CHILD PID: {os.getpid()}")
    sandbox.connection = connection
    result = sandbox.execute(code)

    connection.send(
        {
            "type": "result",
            "result": result
        }
    )
    connection.close()


def run() -> int:
    parser = argparse.ArgumentParser(description="Sandbox CLI")

    parser.add_argument(
        "config_file",
        nargs="?",
        default=None,
        help="Path to the configuration file (default: in config)",
    )
    parser.add_argument(
        "--mcp-stdio",
        type=str,
        default=None,
        help="Path to the MCP stdio file",
    )
    parser.add_argument(
        "--mcp-server",
        type=str,
        default=None,
        help="Path to the MCP server file",
    )

    args = parser.parse_args()
    try:
        if args.config_file:
            config = read_config(args.config_file)
        # Use default configuration if no file is provided
        else:
            config = SandboxConfig()
    except Exception as e:
        raise ValueError(f"{e}")

    mcp_client = None
    if args.mcp_stdio:
        mcp_client = MCPClient(args.mcp_stdio)
        mcp_client.start()

    elif args.mcp_server:
        mcp_client = MCPClient(args.mcp_server)
        mcp_client.start()

    code = sys.stdin.read()
    # create a pipe for inter-process communication
    parent_conn, child_conn = Pipe()
    sandbox = Sandbox(config, mcp_client)
    # run the sandbox in a separate process
    process = Process(target=run_sandbox, args=(sandbox, code, child_conn))
    #print(f"MAIN PID: {os.getpid()}")
    process.start()

    # wait for the result from the sandbox process

    try:
        while True:
            message = parent_conn.recv()

            if message["type"] == "mcp_call":
                if mcp_client is None:
                    raise ValueError("MCP client is not initialized.")

                response = mcp_client.call_tool(
                    message["tool_name"],
                    message["arguments"]
                )

                parent_conn.send(response)

            elif message["type"] == "result":
                result = message["result"]
                break

        process.join() 
        
        if result is None:
            print(f"No result returned from sandbox execution.")
            return 1

        print(result)
   
    finally:
        if mcp_client is not None:
            mcp_client.stop()

    return 0


def main() -> int:
    try:
        return run()
    except Exception as e:
        print(f"{e}", file=sys.stderr)
        return 1



if __name__ == "__main__":
    sys.exit(main())
