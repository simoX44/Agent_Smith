from .docker_manager import DockerManager
from .parsing import parse_task_file, parse_server_args
from fastmcp import FastMCP
import os
import shlex
import sys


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
    sys.exit(f"Error: old_str found {n} times in {path}, expected exactly 1")

with open(path, "w", encoding="utf-8", newline="") as f:
    f.write(text.replace(old, new, 1))
print(f"Successfully edited {path}")
"""


class SWEBenchServer:
	def __init__(self, docker_image: str, transport: str,
			  eval_script: str, host: str, port: int) -> None:
		try:
			self.workdir = os.environ["TESTBED_PATH"]
		except KeyError:
			print("TESTBED_PATH not defined in .env\n"
		 		  "Using default value '/testbed'", file=sys.stderr)
			self.workdir = "/testbed"

		self.docker_manager = DockerManager(docker_image, self.workdir)

        # initialise the server
		self.server = FastMCP("SWE_bench server")
		self._build_tools()

		self.transport = transport
		self.eval_script = eval_script
		self.host = host
		self.port = port

	def start_server(self) -> None:
		"""
		Start the http or stdio server based on the transport method.
		Shutdown the server after it's usage.
		"""
		try:
			if self.transport == "http":
				self.server.run(
					transport="http",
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

		def format_code_tools_output(output: str) -> str:
			"""
			format the code output:
				file:line:content ---> absolute/path/to/file:line content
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

		############# verifying Kane ################
		@self.server.tool
		def how_is_kane_doing() -> dict[str, str | int]:
			"""Asking some news about KAne"""

			return self.docker_manager.exec_command(
				"echo 'Kane is doing great today!'"
				)

		############# File system tools #############
		@self.server.tool
		def read_file(filepath: str, start_line: int, end_line: int) -> dict[str, str | int]:
			"""Read the content of a file with line numbers."""

			# A pipe needs bash, so every value is quoted/cast before interpolation
			return self.docker_manager.exec_command(
				f"cat -n {shlex.quote(filepath)} | sed -n '{int(start_line)},{int(end_line)}p'"
				)

		@self.server.tool
		def edit_file(filepath: str, old_str: str, new_str: str) -> dict[str, str | int]:
			"""
			Replace an exact string in a file with a new string.
			old_str must appear exactly once in the file.
			"""

			# list form: no shell, each argument reaches python untouched
			return self.docker_manager.exec_command(
				["python", "-c", EDIT_FILE_SCRIPT, filepath, old_str, new_str]
			)

		@self.server.tool
		def list_files(directory: str, pattern: str) -> dict[str, str | int]:
			"""List files in a directory matching a given pattern."""

			return self.docker_manager.exec_command(
				["find", directory, "-name", pattern]
			)

		############# Code search tools #############
		@self.server.tool
		def search_code(pattern: str, file_pattern: str) -> dict[str, str | int]:
			"""Perform a grep-like search in the codebase."""

			# -e protects patterns that start with "-"
			output = self.docker_manager.exec_command(
				["grep", "-rn", f"--include={file_pattern}", "-e", pattern, self.workdir]
			)
			output["output"] = format_code_tools_output(output["output"])
			return output

		@self.server.tool
		def search_function_or_class_definition_in_code(name: str) -> dict[str, str | int]:
			"""Find the definition of a function or a class."""

			# -E is needed for | and \s, \b avoids matching "foo" in "foobar"
			output = self.docker_manager.exec_command(
				["grep", "-rnE", "--include=*.py",
				 rf"^\s*(async\s+)?(def|class)\s+{name}\b", self.workdir]
			)
			output["output"] = format_code_tools_output(output["output"])
			return output

		@self.server.tool
		def find_references(name: str, filepath: str = "", line: int = 0) -> dict[str, str | int]:
			"""
			Find all usages of a symbol (function or class) in the codebase.
			filepath and line (where the symbol is defined) are optional hints.
			"""

			# -w matches whole words only: "foo" won't match "foobar"
			# -F treats name as plain text, not a regex
			output = self.docker_manager.exec_command(
				["grep", "-rnwF", "--include=*.py", "-e", name, self.workdir]
			)
			output["output"] = format_code_tools_output(output["output"])
			return output

		############# Execution tools #############
		@self.server.tool
		def run_tests() -> dict[str, str | int]:
			"""Execute the evaluation script."""
			return self.docker_manager.exec_command(self.eval_script)

		@self.server.tool
		def get_patch() -> dict[str, str | int]:
			"""Retrieve the unified git diff of all changes made to the repository, depending on
			the implementation."""
			# no pager is to avoid scrolling and returning the whole text imediately
			return self.docker_manager.exec_command("git --no-pager diff")

		@self.server.tool
		def run_command(command, workdir) -> dict[str, str | int]:
			"""Execute a shell command in the specified working directory.
			Returns the command’s stdout, stderr, and exit code."""
			return self.docker_manager.exec_command(command, workdir=workdir)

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

	serv.start_server()
