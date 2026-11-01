from agent import DockerManager, parse_task_file, parse_server_args
from fastmcp import FastMCP
import shlex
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
    sys.exit(f"Error: old_str found {n} times in {path}, expected exactly 1! "
             "Try to be more precise about old_str by giving more "
             "context of it.")

with open(path, "w", encoding="utf-8", newline="") as f:
    f.write(text.replace(old, new, 1))
print(f"Successfully edited {path}")
"""


class SWEBenchServer:
    def __init__(self, docker_image: str, transport: str,
              eval_script: str, host: str, port: int) -> None:
        self.workdir = "/testbed"
        self.docker_manager = DockerManager(docker_image, self.workdir)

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
                # 5 is the initial space that there was.
                # We do that to keep indentation clean.
                line = line[len(line_num):][5:]    

                lines.append(f"{line_num}: {line}")

            return "\n".join(lines)

        ############# File system tools #############
        @self.server.tool
        def read_file(filepath: str, start_line: int, end_line: int) -> str:
            """Read the content of a file. The output will be given in
            the format:
                    <line_number>: <line_content>
                    <line_number>: <line_content>
                    ...
            """
            if "test" in filepath.removeprefix("/testbed"):
                return output_to_str("", "It is FORBIDEN for you to search/read and execute test files."
                                         " Only use run_test() tool which give you all necessary informations"
                                         " about the errors and expectations of the code output. Call run_test()", 1)

            # A pipe needs bash, so every value is quoted/cast before interpolation
            docker_output = self.docker_manager.exec_command(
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
            docker_output = self.docker_manager.exec_command(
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

            if "test" in directory.removeprefix("/testbed"):
                return output_to_str("", "It is FORBIDEN for you to search/read and execute test files."
                                         " Only use run_test() tool which give you all necessary informations"
                                         " about the errors and expectations of the code output. Call run_test()", 1)

            docker_output = self.docker_manager.exec_command(
                ["find", directory, "-type", "f", "-name", pattern,
                 "-not", "(", "-path", "*.git/*", "-o", "-path",
                 "*egg*info*/*", "-o", "-path", "*.circleci/*", "-o",
                 "-path", "*build/*", ")"], workdir=directory
            )

            return output_to_str(**docker_output)

        @self.server.tool
        def list_directories(directory: str, pattern: str) -> str:
            """List all directories present at all depth of a directory
             matching a given pattern."""

            if "test" in directory.removeprefix("/testbed"):
                return output_to_str("", "It is FORBIDEN for you to search/read and execute test files."
                                         " Only use run_test() tool which give you all necessary informations"
                                         " about the errors and expectations of the code output. Call run_test()", 1)

            docker_output = self.docker_manager.exec_command(
                ["find", directory, "-type", "d", "-name", pattern,
                 "-not", "(", "-path", "*.git*", "-o", "-path",
                 "*egg*info*", "-o", "-path", "*.circleci*", "-o",
                 "-path", "*build/*", ")"], workdir=directory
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
            output = self.docker_manager.exec_command(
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
            output = self.docker_manager.exec_command(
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

            if "test" in filepath.removeprefix("/testbed"):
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
            output = self.docker_manager.exec_command(command,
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
            docker_output = self.docker_manager.exec_command(self.eval_script,
                                                             max_bytes=2_000,
                                                             timeout=100)
            docker_output["output"] += ("\nIf all tests passed, use "
                                        "final_answer(get_patch()) right now"
                                        " in one step! Call literally 'final_answer(get_path())'!"
                                        )
            return output_to_str(**docker_output)

        @self.server.tool
        def get_patch() -> str:
            """Retrieve the unified git diff of all changes made to the repository, depending on
            the implementation.
            Use this tool only inside final_answer() with this format:
                final_answer(get_patch())
            this avoid you to copy the patch and past it to final answer youself."""
            # no pager is to avoid scrolling and returning the whole text imediately
            docker_output = self.docker_manager.exec_command("git --no-pager diff")
            return output_to_str(**docker_output)

        @self.server.tool
        def run_command(command: str, workdir: str) -> str:
            """Execute a shell command in the specified working directory.
            Returns the command’s stdout, stderr, and exit code."""

            if ("test" in workdir.removeprefix("/testbed") or
                any("test" in i for i in command.split("/testbed"))):
                return output_to_str("", "It is FORBIDEN for you to search/read and execute test files."
                                         " Only use run_test() tool which give you all necessary informations"
                                         " about the errors and expectations of the code output. Call run_test()", 1)

            docker_output = self.docker_manager.exec_command(command, workdir=workdir)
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
        self.docker_manager.shutdown_container()


if __name__ == "__main__":
    args = parse_server_args("swebench_server")

    task_input = parse_task_file(args.task_file)

    serv = SWEBenchServer(
        docker_image=task_input.docker_image,
        transport=args.transport,
        eval_script=task_input.eval_script,
        host=args.host,
        port=args.port
    )

    serv.run_server()
