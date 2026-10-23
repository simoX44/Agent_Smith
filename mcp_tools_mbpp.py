from fastmcp import FastMCP
from typing import Dict, Any
from agent.docker_manager import DockerManager
from agent_mbpp.models import MBPPTaskInput
from agent_mbpp.error import AgentError
import asyncio
import sys
from agent_mbpp.parsing import get_server_args, ServerArgs, load_task

mcp = FastMCP("Agent Smith: MBPP Tools")


code = """
def test_duplicate(arraynums):
    seen = set()
    for n in arraynums:
        if n in seen:
            return True
        seen.add(n)
    return False

print(test_duplicate([1, 2, 2]))
"""


class MBPPTools:
    def __init__(self, task: MBPPTaskInput = None) -> None:
        self.task = task

    def run_tests(self, code: str) -> Dict[str, Any]:
        container = DockerManager("python:3.11-slim", "/", name="mbpp_tools_container")
        tests = self.task.test_list
        lst = []
        for test in tests:
            res = container.exec_command(['python', '-c', f'{code} \n{test}'])
            print(res, file=sys.stderr)
            lst.append(res)
        container.container.stop()
        return lst

    def hello_world(self) -> str:
        """Return a simple greeting."""
        return "Hello, World!"


def main():
    args: ServerArgs = get_server_args()

    task = load_task(args.task_file)
    print(f"Loaded task: {task.model_dump_json(indent=2)}", file=sys.stderr)
    tools = MBPPTools(task)
    tools.run_tests(code)  # Example code to run tests

    # if args.transport == "http":
    #     # IN FastMCP HTTP == STREAMABLE-HTTP
    #     mcp.run(transport="http",
    #             host=args.host,
    #             port=args.port,
    #             show_banner=False)
    # else:
    #     mcp.run(show_banner=False)


if __name__ == "__main__":
    try:
        main()
    except AgentError as e:
        print(f"AgentError: {e}", file=sys.stderr)
    except asyncio.exceptions.CancelledError:
        pass
