from .docker_manager import DockerManager
from .parsing import parse_task_file, parse_server_args
from fastmcp import FastMCP


class SWEBenchServer:
	def __init__(self, docker_image: str, transport: str) -> None:
		self.docker_manager = DockerManager(docker_image)
		self.transport = transport
		self.server = FastMCP("SWE_bench server")
		self._build_tools()

	def start_server(self) -> None:
		"""
		Start the http or stdio server based on the transport method.
		Shutdown the server after it's usage.
		"""
		try:
			if self.transport == "http":
				self.server.run(transport="http", host="127.0.0.1", port=8000)
			elif self.transport == "stdio":
				self.server.run()
		finally:
			self.shutdown_server()

	def _build_tools(self):
		"""Build the tools that the server will procure to clients"""

		@self.server.tool
		def talk(name: str):
			"""echo in the name is talking in the terminal"""
			return self.docker_manager.exec_command(f"echo {name} is talking")

	def shutdown_server(self):
		"""Shutdown and remove the container"""
		self.docker_manager.shutdown_container()
		print("stopped the server")

# implement a cleaner server shutdown
if __name__ == "__main__":
	args = parse_server_args("swebench_server")

	task_file = parse_task_file(args.task_file)

	serv = SWEBenchServer(task_file.docker_image, args.transport)
	serv.start_server()
