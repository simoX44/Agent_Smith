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

	def exec_command(self, command: str, workdir=None, timeout: int=5,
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

		b_output, b_error, truncated = b"", b"", False

		for out, err in api.exec_start(exec_id, stream=True, demux=True):
			if truncated:
				continue

			if out:
				b_output += out
			if err:
				b_error += err

			if len(b_output) > max_bytes:
				b_output = b_output[:max_bytes]
				truncated = True
			if len(b_error) > max_bytes:
				b_error = b_error[:max_bytes]
				truncated = True

		stdout = b_output.decode("utf-8", errors="replace")
		stderr = b_error.decode("utf-8", errors="replace")

		if truncated:
			stdout += f"\n[Output was truncated to {max_bytes} bytes]"

		exit_code = api.exec_inspect(exec_id)["ExitCode"]
		if exit_code == 124:
			stdout += f"\n[Command timed out after {timeout}s]"

		# in case process did not respond to timeout
		elif exit_code == 137:
			stdout += f"\n[process was killed after {timeout + 5}s]"

		return {"output": stdout,
				"errors": stderr,
		        "exit_code": exit_code}

	def shutdown_container(self):
		"""stop then remove the running conrainer"""
		self.container.remove(force=True)


# test
if __name__ == "__main__":
	try:
		manager = DockerManager('debian:bookworm')
		print(manager.exec_command("yes"))
	finally:
		manager.shutdown_container()
