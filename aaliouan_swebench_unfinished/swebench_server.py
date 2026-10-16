from .docker_manager import DockerManager
from .parsing import parse_task_file, parse_server_args
from fastmcp import FastMCP
import os
import sys


class SWEBenchServer:
	def __init__(self, docker_image: str, transport: str,
			  eval_script: str, host: str, port: int) -> None:
		self.docker_manager = DockerManager(docker_image)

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
			blocks = output.split(":", 2)

			# Just in case of buggy output
			if len(blocks) != 3:
				return output

			blocks[0] = "/testbed" + blocks[0]
			return (f"{blocks[0]}:{blocks[1]} {blocks[2]}")

		############# verifying Kane ################
		@self.server.tool
		def how_is_kane_doing() -> dict[str, str | int]:
			"""Asking some news about KAne"""

			return self.docker_manager.exec_command(
				"echo 'Kane is doing great today!'"
				)

		############# File system tools #############
		@self.server.tool
		def read_file(filepath, start_line, end_line) -> dict[str, str | int]:
			"""Read the content of a file with line numbers."""

			return self.docker_manager.exec_command(
				f"cat -n {filepath} | sed -n '{end_line + 1}q;{start_line},{end_line}p'"
				)

		@self.server.tool
		def edit_file(filepath, old_str, new_str) -> dict[str, str | int]:
			"""Replace an exact string in a file with a new string."""

			return self.docker_manager.exec_command(
				f"sed -i 's/{old_str}/{new_str}/g' {filepath}"
				)

		@self.server.tool
		def list_files(directory, pattern) -> dict[str, str | int]:
			"""List files in a directory matching a given pattern."""

			return self.docker_manager.exec_command(
				f"ls -la {pattern} {directory}"
			)

		############# Code search tools #############
		@self.server.tool
		def search_code(pattern, file_pattern) -> dict[str, str | int]:
			"""Perform a grep-like search in the codebase."""

			output = self.docker_manager.exec_command(
				f'grep -rn --include="{file_pattern}" {pattern} .'
			)
			output["output"] = format_code_tools_output(output["output"])
			return output

		@self.server.tool
		def search_function_or_class_definition_in_code(name) -> dict[str, str | int]:
			"""Find the definition of a function or a class."""

			output = self.docker_manager.exec_command(
				f'grep -rn "(def|class)\s+{name}" .'
			)
			output["output"] = format_code_tools_output(output["output"])
			return output

		@self.server.tool
		def find_references(name, filepath, line) -> dict[str, str | int]:
			"""Find all usages of a symbol (function or class)."""

			output = self.docker_manager.exec_command(
				f"sed -n '{line + 1};{line},{line}p' {filepath} | grep -n {name}"
			)
			output = format_code_tools_output(f"{filepath}:{output['output']}")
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
