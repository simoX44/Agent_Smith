from .docker_manager import DockerManager
from .parsing import parse_task_file, parse_server_args
from fastmcp import FastMCP


class SWEBenchServer:
	def __init__(self, docker_image: str, transport: str, host: str, port: int) -> None:
		self.docker_manager = DockerManager(docker_image)

        # initialise the server
		self.server = FastMCP("SWE_bench server")
		self._build_tools()

		self.transport = transport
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

		@self.server.tool
		def talk(name: str):
			"""echo in the name is talking in the terminal"""
			return self.docker_manager.exec_command(f"echo {name} is talking")

	def shutdown_server(self):
		"""Shutdown and remove the container"""
		self.docker_manager.shutdown_container()


if __name__ == "__main__":
	args = parse_server_args("swebench_server")

	task_input = parse_task_file(args.task_file)

	serv = SWEBenchServer(
		task_input.docker_image,
		args.transport,
		args.host,
		args.port
	)

	serv.start_server()
