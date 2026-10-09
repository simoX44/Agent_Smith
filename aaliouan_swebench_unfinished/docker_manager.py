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
		except Exception:
			print(f"image not found localy, pulling {docker_image} from dockerhub.")
			cls.client.images.pull(docker_image)

	@classmethod
	def run_container(cls, docker_image) -> docker.models.containers.Container:
		"""Run a container from the given image"""

		# The image will be pulled if not already present
		# Http will pull it here, stdio will run it immediately,
		# because it already pulled it with pull_image()
		container = cls.client.containers.run(docker_image, command="sleep infinity", detach=True)

		return container

	def exec_command(self, command: str) -> dict[str, str | int]:
		"""Execute the given command inside the container object"""
		exit_code, output = self.container.exec_run(["/bin/bash", "-c", command])

		# decode('utf-8') is used to erase the /n and " present in the output
		return {"output": output.decode('utf-8'),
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
