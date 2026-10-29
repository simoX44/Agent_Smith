from fastmcp import FastMCP
from typing import Dict, Any
from agent.docker_manager import DockerManager
from agent_mbpp.models import MBPPTaskInput
from agent_mbpp.error import AgentError
import asyncio
import sys
import textwrap
import ast
from enum import Enum, auto
from agent_mbpp.parsing import get_server_args, ServerArgs, load_task

mcp = FastMCP("Agent Smith: MBPP Tools")

RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
MAGENTA = "\033[95m"
CYAN = "\033[96m"
RESET = "\033[0m"


class Status(Enum):
    """Enum representing the status of MBPP tools."""

    OK = auto()
    ERROR = auto()
    SYNTAX_ERROR = auto()


class MBPPTools:
    def __init__(self, task: MBPPTaskInput = None) -> None:
        self.task = task
        self.container: DockerManager = DockerManager(
            docker_image="python:3.11-slim",
            workdir="/",
            name="mbpp_tools_container")
        self.register_tools()

    def _create_script(self, code: str, test: str) -> str:
        return (
            textwrap.dedent(code).strip("\n") + "\n\n"
            + textwrap.dedent(test).strip("\n") + "\n"
            + 'print("PASS")\n'
        )

    def _execute_test(self, code: str, test: str) -> Dict[str, Status | str]:
        """Run a single test case against the provided code.
        Args:
            code (str): The code to be tested.
            test (str): The test case to run.
        Returns:
            {
                "status": Status: The status of the test execution (OK, ERROR, SYNTAX_ERROR).
                "output": string made of the output of the container execution.
                "error" : string The error message if an exception occurred or empty string if no error occurred.
            }
        """
        try:
            block = self._create_script(code, test)
            ast.parse(block)  # Validate the code block
            print(f"{YELLOW}Executing test:\n{block}{RESET}", file=sys.stderr)
            res = self.container.exec_command(['python', '-c', block])
            print(f"{GREEN}Result: {res}{RESET}", file=sys.stderr)
            # if res.get("errors") and not res.get("output"):
                # return {"status": Status.ERROR,
                #         "output": "",
                #         "error": res.get("errors", "")}
            # else:
            return {"status": Status.OK,
                    "output": res.get("output", ""),
                    "error": res.get("errors", "")}
        except SyntaxError as e:
            print(f"{RED}Syntax error in code block: {e}{RESET}", file=sys.stderr)
            return {"status": Status.SYNTAX_ERROR,
                    "output": "",
                    "error": f"{str(e)} \nBlock:\n{block}"}
        except Exception as e:
            print(f"{RED}Error during test execution: {e}{RESET}", file=sys.stderr)
            return {"status": Status.ERROR,
                    "output": "",
                    "error": str(e)}

    def register_tools(self):
        """Register the tools with FastMCP."""
        @mcp.tool()
        def run_tests(code: str) -> Dict[str, bool | str]:
            # return {"success": False, "output": "No task loaded."}
            """Run the provided code against the test cases in the task.
            This function runs a block of code against the test cases defined in the MBPP task.
            It returns a dictionary indicating whether all tests passed and the output of the test execution.
            Args:
                code (str): The code to be tested.
            Returns:
                Dict[str, str | bool]: A dictionary containing the status and output of the test results.
                {
                    "success": bool: True if all tests passed, False otherwise.
                    "output": str: The output of the test execution or error message.
                }
            Example:
               run_tests("def add(a, b): return a + b")
            """
            if not code:
                return {"success": False, "output": "No code provided."}
            try:
                # print(f"{YELLOW}Running tests for code:\n{code}{RESET}", file=sys.stderr)
                status = True
                for test in self.task.test_list:
                    res = self._execute_test(code, test)
                    print(f"{CYAN}Test '{test}' result: {res}{RESET}", file=sys.stderr)
                    if res["status"] == Status.SYNTAX_ERROR:
                        # print(f"{RED}Syntax error in test '{test}': {res['error']}{RESET}", file=sys.stderr)
                        return {"success": False, "output": f"Syntax error: {res['error']}"}
                    elif res["status"] == Status.ERROR:
                        # print(f"{RED}Error in test '{test}': {res['error']}{RESET}", file=sys.stderr)
                        return {"success": False, "output": f"Error: {res['error']}"}
                    elif res["status"] == Status.OK:
                        if "PASS" not in res["output"]:
                            # print(f"{RED}Test '{test}' failed. Output:\n{res['output']}{RESET}", file=sys.stderr)
                            return {"success": False,
                                    "output": (f"Test '{test}' failed. "
                                               f"Output:\n{res['output']}")}
                return {
                    "success": status,
                    "output": "All tests passed."}
            except Exception as e:
                return {
                    "success": False,
                    "output": str(e)}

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
