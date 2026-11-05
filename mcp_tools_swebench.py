from agent import (DockerManager, LocalManager, ServerArgs, SWEBenchTaskInput,
                   load_task, get_server_args)
from fastmcp import FastMCP
import shlex
import signal
import sys
import os


# Executed inside the container by edit_file.
# The path, old_str and new_str arrive through sys.argv, never inside
# the code itself, so quotes, backslashes, $ or newlines can't break it.
EDIT_FILE_SCRIPT = """
import sys

path, old, new = sys.argv[1:4]
if not old:
    sys.exit("Error: old_str is empty")

try:
    # newline="" keeps the file's original line endings (\\r\\n stays \\r\\n)
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
except OSError as e:
    sys.exit(f"Error: cannot read {path}: {e}")

n = text.count(old)
if n != 1:
    sys.exit(f"Error: old_str found {n} times in {path}, expected exactly 1!"
             "Try to be more precise about old_str by giving more"
             "context of it."
             "The read_file() tool tend to add 1 additional space between the colon and"
             " the content. Take that in consideration."
             "Ex:"
             "read_file ourput --> [200: print('hello world')]"
             "real_file_content --> [print('hello world')]"
             f"old_str received:{old}")

with open(path, "w", encoding="utf-8", newline="") as f:
    f.write(text.replace(old, new, 1))
print(f"Successfully edited {path}")
"""


class SWEBenchServer:
    def __init__(self, transport: str, host: str, port: int,
                 eval_script: str | None=None,
                 docker_image: str | None=None) -> None:
        """
        If there is no docker image and the variable TESTBED_PATH
        have beed given, then use the local manager.

        If there is a docker image, then use the docker manager
        """

        signal.signal(signal.SIGTERM, lambda signum, frame: exit(0))

        if not docker_image:
            try:
                self.workdir = os.environ["TESTBED_PATH"]
            except KeyError:
                raise KeyError("TESTBED_PATH not found.")
            self.manager = LocalManager(self.workdir)
        else:
            self.workdir = "/testbed"
            self.manager = DockerManager(docker_image, self.workdir)

        # initialise the server
        self.server = FastMCP("SWE_bench server")
        self._build_tools()
        self._build_prompt()
        self._build_resource()

        self.transport = transport
        self.eval_script = eval_script
        self.host = host
        self.port = port

    def run_server(self) -> None:
        """
        Start the http or stdio server based on the transport method.
        Shutdown the server after it's usage.
        """
        try:
            if self.transport in {"http", "streamable-http"}:
                self.server.run(
                    transport="streamable-http",
                    host=self.host,
                    port=self.port,
                    show_banner=False
                )

            elif self.transport == "stdio":
                self.server.run(show_banner=False)
        finally:
            self.shutdown_server()

    def _build_tools(self):
        """Build the tools that the server will procure to clients"""

        def output_to_str(output: str, errors: str, exit_code: int):
            result = f"----------output-----------\n{output}\n"
            result += f"----------errors-----------\n{errors}\n"
            result += f"\nexit code: {exit_code}"
            return result

        def format_code_tools_output(output: str) -> str:
            """
            format the code output:
                file:line:content ---> file:line content
            """
            lines = []
            for line in output.splitlines():
                blocks = line.split(":", 2)

                # Keep lines that don't match (truncation notice, errors...)
                if len(blocks) != 3:
                    lines.append(line)
                else:
                    lines.append(f"{blocks[0]}:{blocks[1]} {blocks[2]}")
            
            return "\n".join(lines)

        def format_filesystem_output(output: str) -> str:
            """
            format a filesystem output:
                   line    content ---> line: content
            """
            lines = []
            for l in output.splitlines():
                line = l.strip()

                line_num = ""
                for i in line:
                    if i.isnumeric():
                        line_num += i
                    else:
                        break
                # 1 is the initial tab that there was.
                # We do that to keep indentation clean.
                line = line[len(line_num):][1:]

                lines.append(f"{line_num}: {line}")

            return "\n".join(lines)

        def _find_cmd(directory: str, ftype: str, pattern: str) -> list[str]:
            excluded = [".git", ".venv", "venv", "env", "__pycache__", "node_modules",
                        "build", "*.egg-info", ".circleci", ".mypy_cache", ".pytest_cache"]

            prune = []
            for d in excluded:
                prune += ["-o", "-name", d] if prune else ["-name", d]
            return ["find", directory,
                    "(", *prune, ")", "-prune",
                    "-o", "-type", ftype, "-name", pattern, "-print"]


        ############# File system tools #############
        @self.server.tool
        def read_file(filepath: str, start_line: int, end_line: int) -> str:
            """Read the content of a file. The output will be given in
            the format:
                    <line_number>: <line_content>
                    <line_number>: <line_content>
                    ...
            each line is:
                the number, a colon, one space, then the exact content;
            this prefix is not part of the file; remove it when you copy text into edit_file
            """
            if "test" in filepath.removeprefix(self.workdir):
                return output_to_str(
                    "",
                    "It is FORBIDEN for you to search/read and execute test files."
                    " Only use run_test() tool which give you all necessary informations"
                    " about the errors and expectations of the code output. Call run_test()",
                    1)
            if start_line <= 0 or end_line <= 0:
                return output_to_str(
                    "",
                    "Line need to be superior to 0",
                    1)

            # A pipe needs bash, so every value is quoted/cast before interpolation
            docker_output = self.manager.exec_command(
                f"cat -n {shlex.quote(filepath)} | sed -n '{start_line},{end_line}p'",
                workdir=os.path.dirname(filepath))
            docker_output["output"] = format_filesystem_output(docker_output["output"])
            return output_to_str(**docker_output)

        @self.server.tool
        def edit_file(filepath: str, old_str: str, new_str: str) -> str:
            """
            Replace an exact string in a file with a new string.
            old_str must appear exactly once in the file.
            Be careful about the whitespaces when using this tool.
            Use triple quotes when using a multi-line string and single,
            else you can use a single quote.
            """

            # list form: no shell, each argument reaches python untouched
            docker_output = self.manager.exec_command(
                ["python", "-c", EDIT_FILE_SCRIPT, filepath, old_str, new_str],
                workdir=os.path.dirname(filepath)
            )
            return output_to_str(**docker_output)

        @self.server.tool
        def list_files(directory: str, pattern: str) -> str:
            """List every files at all depth of a directory matching a
            given pattern.
            The pattern is the pattern of the filename, not the path.
            Output of list_files can be very long if pattern is vague,
            Try using it with precise directories, and prioritize
            list_directories() when using vague regex.
            """

            if "test" in directory.removeprefix(self.workdir):
                return output_to_str("", "It is FORBIDEN for you to search/read and execute test files."
                                         " Only use run_test() tool which give you all necessary informations"
                                         " about the errors and expectations of the code output. Call run_test()", 1)

            docker_output = self.manager.exec_command(
                _find_cmd(directory, "f", pattern), workdir=directory
            )

            return output_to_str(**docker_output)

        @self.server.tool
        def list_directories(directory: str, pattern: str) -> str:
            """List all directories present at all depth of a directory
             matching a given pattern."""

            if "test" in directory.removeprefix(self.workdir):
                return output_to_str("", "It is FORBIDEN for you to search/read and execute test files."
                                         " Only use run_test() tool which give you all necessary informations"
                                         " about the errors and expectations of the code output. Call run_test()", 1)

            docker_output = self.manager.exec_command(
                _find_cmd(directory, "d", pattern), workdir=directory
            )
            return output_to_str(**docker_output)

        ############# Code search tools #############
        @self.server.tool
        def search_code(pattern: str, file_pattern: str) -> str:
            """Search for a given pattern in the files matching the file_pattern.
            This return the files and lines where the pattern is present.
            The retunr format of the tool is:
                file:line content"""

            # -e protects patterns that start with "-"
            output = self.manager.exec_command(
                ["grep", "-rnE", f"--include={file_pattern}", pattern, self.workdir]
            )
            output["output"] = format_code_tools_output(output["output"])
            return output_to_str(**output)

        @self.server.tool
        def search_function_or_class_definition_in_code(name: str) -> str:
            """Find the definition of a function or a class,
            based on it's name only. This retuned the places where the
            definition was found in the format:
                file:line content"""

            # -E is needed for | and \s, \b avoids matching "foo" in "foobar"
            output = self.manager.exec_command(
                ["grep", "-rnE", "--include=*.py",
                 rf"^\s*(async\s+)?(def|class)\s+{name}\b", self.workdir]
            )
            output["output"] = format_code_tools_output(output["output"])
            return output_to_str(**output)

        @self.server.tool
        def find_references(name: str, filepath: str = "", line: int = 0) -> str:
            """
            Find all usages of a symbol (function, class or variable) in the
            codebase. This return every place where the symbol is used, not it's
            definition. Use search_function_or_class_definition_in_code() for
            searching about the definition.
            filepath and line (where the symbol is defined) are optional hints.
            The return format is:
                file:line content
            """

            if "test" in filepath.removeprefix(self.workdir):
                return output_to_str("", "It is FORBIDEN for you to search/read and execute test files."
                                         " Only use run_test() tool which give you all necessary informations"
                                         " about the errors and expectations of the code output. Call run_test()", 1)

            # -w matches whole words only: "foo" won't match "foobar"
            # -F treats name as plain text, not a regex

            pattern = r'(?<!class\s)(?<!def\s)\b' + name

            # search in the given file, or in the whole codebase
            if filepath:
                command = ["grep", "-HnP", pattern, filepath]
            else:
                command = ["grep", "-rnP", "--include=*.py", pattern, self.workdir]
            output = self.manager.exec_command(command,
                                                      workdir=os.path.dirname(filepath))

            # keep only the matches on the given line (file:line:content)
            if line:
                output["output"] = "\n".join(
                    l for l in output["output"].splitlines()
                    if l.split(":", 2)[1:2] == [str(line)]
                )

            output["output"] = format_code_tools_output(output["output"])
            return output_to_str(**output)

        ############# Execution tools #############
        @self.server.tool
        def run_tests() -> str:
            """
            Execute the evaluation script.
            This returns tells you if the code passed or not, and tell you
            which tests didn't pass.
            """
            if self.eval_script:
                docker_output = self.manager.exec_command(self.eval_script,
                                                          max_bytes=2_000,
                                                          timeout=100)
                docker_output["output"] += ("\nIf all tests passed, use "
                                            "final_answer(get_patch()) right now"
                                            " in one step! Call literally 'final_answer(get_path())'!"
                                            )
                return output_to_str(**docker_output)
            else:
                return "No eval script found"

        @self.server.tool
        def get_patch() -> str:
            """Retrieve the unified git diff of all changes made to the repository, depending on
            the implementation.
            Use this tool only inside final_answer() with this format:
                final_answer(get_patch())
            this avoid you to copy the patch and past it to final answer youself."""
            docker_output = self.manager.exec_command("git -c core.fileMode=false diff",
                                                             max_bytes=19_000,
                                                             timeout=100)
            return output_to_str(**docker_output)

        @self.server.tool
        def run_command(command: str, workdir: str) -> str:
            """Execute a shell command in the specified working directory.
            Returns the command’s stdout, stderr, and exit code."""

            if ("test" in workdir.removeprefix(self.workdir) or
                any("test" in i for i in command.split("/testbed"))):
                return output_to_str("", "It is FORBIDEN for you to search/read and execute test files."
                                         " Only use run_test() tool which give you all necessary informations"
                                         " about the errors and expectations of the code output. Call run_test()", 1)

            docker_output = self.manager.exec_command(command, workdir=workdir)
            return output_to_str(**docker_output)

    def _build_prompt(self):
        @self.server.prompt
        def a_prompt():
            """return a life lesson"""
            return "Aim hight!"

    def _build_resource(self):
        @self.server.resource("resource://greeting")
        def a_resource():
            """Greet the traveler"""
            return "greeting traveler!"

    def shutdown_server(self) -> None:
        """Shutdown and remove the container"""
        self.manager.shutdown()


if __name__ == "__main__":
    args: ServerArgs = get_server_args()

    if args.task_file:
        task_input: SWEBenchTaskInput = load_task(args.task_file, "swebench")
        serv = SWEBenchServer(
            docker_image=task_input.docker_image,
            transport=args.transport,
            eval_script=task_input.eval_script,
            host=args.host,
            port=args.port
        )
    else:
        serv = SWEBenchServer(
            transport=args.transport,
            host=args.host,
            port=args.port
        )

    serv.run_server()
