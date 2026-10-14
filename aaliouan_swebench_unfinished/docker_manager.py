import docker


class DockerManager:
	client = docker.from_env()

	def __init__(self, docker_image: str):
		self.container = self.run_container(docker_image)
		# The docker SDK automatically tracks the ID under the hood.
		# You can still view it with container.id

	@classmethod
	def pull_image(cls, docker_image):
		"""Verify if the image is present in local, if not then pull it from docker hub"""

		try:
			cls.client.images.get(docker_image)
		except docker.errors.NotFound:
			print(f"image not found localy, pulling {docker_image} from dockerhub.")

			try:
				cls.client.images.pull(docker_image)
			except docker.errors.NotFound:
				raise ValueError(f"Error: Image [{docker_image}] not found on dockerhub.\n"
		  			  			 "Please retry with a valid image.")
		except Exception as e:
			raise ValueError(f"An error occured while pulling the image:\n{e}")

	@classmethod
	def run_container(cls, docker_image) -> docker.models.containers.Container:
		"""Run a container from the given image"""

		# The image will be pulled if not already present
		# Http will pull it here, stdio will run it immediately,
		# because it already pulled it with pull_image()
		container = cls.client.containers.run(docker_image, command="sleep infinity", detach=True)

		return container

	def exec_command(self, command: str, timeout: int=1,
				  max_bytes: int=10_000) -> dict[str, str | int]:
		"""
		Execute the given command inside the container object,
		with a timeout, and a maximum byte to output.
		"""

		api = self.client.api
		exec_id = api.exec_create(
			self.container.id,
			cmd=[
				"timeout", "--kill-after=5", str(timeout),
				"/bin/bash", "-c", command
			]
		)

		output, truncated = b"", False

		for chunk in api.exec_start(exec_id, stream=True):
			output += chunk
			if len(output) > max_bytes:
				output = output[:max_bytes]
				truncated = True
				break

		text = output.decode("utf-8", errors="replace")

		if truncated:
			text += f"\n[Output was truncated to {max_bytes} bytes]"

		exit_code = api.exec_inspect(exec_id)["ExitCode"]
		if exit_code == 124:
			text += f"\n[Command timed out after {timeout}s]"

		# decode('utf-8') is used to pass from bytes to string values
		return {"output": text,
		        "exit_code": exit_code}

	def shutdown_container(self):
		"""stop then remove the running conrainer"""
		self.container.remove(force=True)


# # test
# if __name__ == "__main__":
# 	try:
# 		manager = DockerManager('debian:bookworm')
# 		print(manager.exec_command("echo 'hello from inside' | wc -l"))
# 	finally:
# 		manager.shutdown_container()
