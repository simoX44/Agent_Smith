from fastmcp import FastMCP
from typing import Dict, Any
from agent.docker_manager import DockerManager
from agent_mbpp.models import MBPPTaskInput
from agent_mbpp.error import AgentError
import asyncio
import sys
import textwrap
import ast
from agent_mbpp.parsing import get_server_args, ServerArgs, load_task

mcp = FastMCP("Agent Smith: MBPP Tools")

RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
MAGENTA = "\033[95m"
CYAN = "\033[96m"
RESET = "\033[0m"

class MBPPTools:
    def __init__(self, task: MBPPTaskInput = None) -> None:
        self.task = task
        self.container: DockerManager = DockerManager(
            docker_image="python:3.11-slim",
            workdir="/",
            name="mbpp_tools_container")
        self.register_tools()

    def _create_code_block(self, code: str, test: str) -> str:
        """Create a code block that includes the provided code and test case.
        Args:
            code (str): The code to be tested.
            test (str): The test case to run.
        Returns:
            str: A string containing the code block to be executed.
        """
        indented_code = textwrap.indent(code, '    ')
        block = textwrap.dedent(f"""
try:
    {indented_code}
    {test}
    print("PASS")
except Exception as e:
    print("FAIL")
    raise""")
        print(f"{MAGENTA}Created code block:\n{block}{RESET}", file=sys.stderr)
        return block

    def _execute_test(self, code: str, test: str) -> Dict[str, str | int]:
        """Run a single test case against the provided code.
        Args:
            code (str): The code to be tested.
            test (str): The test case to run.
        Returns:
            Dict[str, str | int]: A dictionary containing the status and output of the test result.
        """
        block = self._create_code_block(code, test)
        print(f"{RED}{block}{RESET}", file=sys.stderr)
        ast.parse(block)  # Validate the code block
        print(f"{YELLOW}Executing test: {test}{RESET}", file=sys.stderr)
        res = self.container.exec_command(['python', '-c', block])
        print(f"{GREEN}Result: {res}{RESET}", file=sys.stderr)
        return res

    def register_tools(self):
        """Register the tools with FastMCP."""
        @mcp.tool()
        def run_tests(code: str) -> Dict[str, bool | str]:
            """Run the provided code against the test cases in the task.
            Args:
                code (str): The code to be tested.
            Returns:
                Dict[str, str | bool]: A dictionary containing the status and output of the test results.
            """
            try:
                print(f"{YELLOW}Running tests for code:\n{code}{RESET}", file=sys.stderr)
                status = True
                for test in self.task.test_list:
                    res = self._execute_test(code, test)
                    if "FAIL" in res.get("output", ""):
                        status = False
                        raise Exception(f"Test failed: {test}\nOutput: {res.get('output', '')}")
                me = {"success": status,
                        "output": "All tests passed."}
                print(f"{GREEN}All tests passed. \n{me}{RESET}", file=sys.stderr)
                return me
            except Exception as e:
                print(f"{RED}Error during test execution: {e}{RESET}", file=sys.stderr)
                me =  {"success": False,
                        "output": str(e)}
                print(f"{RED}Returning error result:\n{me}{RESET}", file=sys.stderr)
                return me

    def stop(self):
        """Shutdown the Docker container."""
        self.container.shutdown_container()

    def hello_world(self) -> str:
        """Return a simple greeting."""
        return "Hello, World!"


def main():
    args: ServerArgs = get_server_args()

    task = load_task(args.task_file)
    # print(f"Loaded task: {task.model_dump_json(indent=2)}", file=sys.stderr)
    tools = MBPPTools(task)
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

    try:
        if args.transport == "http":
            # IN FastMCP HTTP == STREAMABLE-HTTP
            mcp.run(transport="http",
                    host=args.host,
                    port=args.port,
                    show_banner=False)
        else:
            mcp.run(show_banner=False)
    except KeyboardInterrupt:
        print(f"{RED}Shutting down MBPP Tools...{RESET}", file=sys.stderr)
    finally:
        tools.stop()


if __name__ == "__main__":
    try:
        main()
    except AgentError as e:
        print(f"AgentError: {e}", file=sys.stderr)
    except asyncio.exceptions.CancelledError:
        pass
