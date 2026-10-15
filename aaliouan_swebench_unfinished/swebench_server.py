from .docker_manager import DockerManager
from .parsing import parse_task_file, parse_server_args
from fastmcp import FastMCP
import os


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

		def format_code_tools_output(output: str):
			"""
			format the code output:
				file:line:content ---> absolute/path/to/file:line content
			"""
			blocks = output.split(":")

			absolute_path = os.path.abspath(blocks[0])
			return (f"{absolute_path}:{blocks[1]} {blocks[2]}")

		# File system tools
		@self.server.tool
		def read_file(filepath, start_line, end_line):
			"""Read the content of a file with line numbers."""

			return self.docker_manager.exec_command(
				f"cat -n {filepath} | sed -n '{end_line + 1}q;{start_line},{end_line}p'"
				)

		@self.server.tool
		def edit_file(filepath, old_str, new_str):
			"""Replace an exact string in a file with a new string."""

			return self.docker_manager.exec_command(
				f"sed -i 's/{old_str}/{new_str}/g' {filepath}"
				)

		@self.server.tool
		def list_files(directory, pattern):
			"""List files in a directory matching a given pattern."""

			return self.docker_manager.exec_command(
				f"ls -la {pattern} {directory}"
			)

		# Code search tools
		@self.server.tool
		def search_code(pattern, file_pattern):
			"""Perform a grep-like search in the codebase."""
			# not formated, actual format: file:line:content

			return self.docker_manager.exec_command(
				f'grep -rn --include="{pattern}" {file_pattern}'
			)

		@self.server.tool
		def search_function_or_class_definition_in_code(name):
			"""Find the definition of a function or a class."""

			# not formated, actual format: file:line:content
			return self.docker_manager.exec_command(
				f'grep -rn {name}'
			)

		@self.server.tool
		def find_references(name, filepath, line):
			"""Find all usages of a symbol (function or class)."""

			# not formated, actual format: line:content
			return self.docker_manager.exec_command(
				f"sed -n '{line + 1};{line},{line}p' {filepath} | grep -n {name}"
			)

		# Execution tools
		@self.server.tool
		def run_tests():
			"""Execute the evaluation script."""
			return self.docker_manager.exec_command(self.eval_script)

		def get_patch():
			"""Retrieve the unified git diff of all changes made to the repository, depending on
			the implementation."""
			return self.docker_manager.exec_command("git --no-pager diff")

		def run_command(command, workdir):
			"""Execute a shell command in the specified working directory.
			Returns the command’s stdout, stderr, and exit code."""
			return self.docker_manager.exec_command(command, workdir)

	def shutdown_server(self):
		"""Shutdown and remove the container"""
		self.docker_manager.shutdown_container()


if __name__ == "__main__":
	args = parse_server_args("swebench_server")

	task_input = parse_task_file(args.task_file)

	serv = SWEBenchServer(
		task_input.docker_image,
		task_input.eval_script,
		args.transport,
		args.host,
		args.port
	)

	serv.start_server()
