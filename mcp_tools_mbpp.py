from fastmcp import FastMCP
from typing import Dict, Any
from agent.docker_manager import DockerManager
from agent_mbpp.models import MBPPTaskInput
from agent_mbpp.error import AgentError
import asyncio
import sys
import textwrap
from agent_mbpp.parsing import get_server_args, ServerArgs, load_task

mcp = FastMCP("Agent Smith: MBPP Tools")


class MBPPTools:
    def __init__(self, task: MBPPTaskInput = None) -> None:
        self.task = task
        self.register_tools()

    def register_tools(self):

        @mcp.tool()
        def run_tests(code: str) -> Dict[str, bool | str]:
            """Run the provided code against the test cases in the task.
            Args:
                code (str): The code to be tested.
            Returns:
                Dict[str, str]: A dictionary containing the status and output of the test results.
            """

            print(f"\nRunning tests for code:\n{code}", file=sys.stderr)
            container = DockerManager("python:3.11-slim", "/",
                                      name="mbpp_tools_container")
            fixed_code = textwrap.indent(code, "    ")
            status = True
            for test in self.task.test_list:
                block = f"""
    try:
        {fixed_code}
        {test}
        print("PASS")
    except Exception as e:
        print("FAIL")
        raise
    """
                # print(f"BLOCK:\n{block}", file=sys.stderr)
                res = container.exec_command(['python', '-c', block])
                # print(res, file=sys.stderr)
                if "FAIL" in res.get("output", ""):
                    status = False
                    break
            container.shutdown_container()
            if status is True:
                return {"success": status, "output": "All tests passed."}
            else:
                return {"success": status, "output": f"{str(res)}"}

    def hello_world(self) -> str:
        """Return a simple greeting."""
        return "Hello, World!"


def main():
    args: ServerArgs = get_server_args()

    task = load_task(args.task_file)
    # print(f"Loaded task: {task.model_dump_json(indent=2)}", file=sys.stderr)
    MBPPTools(task)
#     code = """
# def test_duplicate(arraynums):
#     seen = set()
#     for n in arraynums:
#         if n in seen:
#             return True
#         seen.add(n)
#     return False
# """
#     result = tools.run_tests(code)  # Example code to run tests
#     print(f"Test result: {result}", file=sys.stderr)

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
    except AgentError as e:
        print(f"AgentError: {e}", file=sys.stderr)
    except asyncio.exceptions.CancelledError:
        pass
