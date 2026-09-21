import argparse
from sandbox.config import SandboxConfig
from sandbox.sandbox import Sandbox
import json
import sys


def read_config(config_file: str) -> SandboxConfig:
    """Read the configuration file and return a SandboxConfig object."""
    
    try:
        with open(config_file, "r") as f:
            config_data = json.load(f)
            return SandboxConfig(**config_data)
    except Exception as e:
        raise ValueError(f"Error reading configuration file: {e}")

def main():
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

    code = sys.stdin.read()
    result =  Sandbox(config).execute(code)
    print(result)



if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Error: {e}")
        #print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
