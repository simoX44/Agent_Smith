import docker
import sys


class DockerManager:
    client = docker.from_env()

    def __init__(self, docker_image: str, workdir: str, name: str | None = None):
        # The docker SDK automatically tracks the ID under the hood.
        # You can still view it with container.id
        self.workdir = workdir
        self.container = self.run_container(docker_image, name)
        self.verif_workdir()

    @classmethod
    def pull_image(cls, docker_image):
        """Verify if the image is present in local, if not then pull it from docker hub"""

        try:
            cls.client.images.get(docker_image)
        except docker.errors.NotFound:
            print(
                f"image not found localy, pulling {docker_image} from dockerhub.",
                file=sys.stderr,
            )

            try:
                cls.client.images.pull(docker_image)
            except docker.errors.NotFound:
                raise ValueError(
                    f"Error: Image [{docker_image}] not found on dockerhub.\n"
                    "Please retry with a valid image."
                )
        except Exception as e:
            raise ValueError(f"An error occured while pulling the image:\n{e}")

    @classmethod
    def run_container(
        cls, docker_image: str, name: str | None = None
    ) -> docker.models.containers.Container:
        """Run a container from the given image"""

        # The image will be pulled if not already present
        # Http will pull it here, stdio will run it immediately,
        # because it already pulled it with pull_image()
        run_options = {"command": "sleep infinity", "detach": True}
        if name is not None:
            run_options["name"] = name

        container = cls.client.containers.run(docker_image, **run_options)
        return container

    def verif_workdir(self):
        """Verify if the workdir exist inside the container"""
        # run from "/" because docker can't chdir into a workdir that doesn't exist
        output = self.exec_command(["test", "-d", self.workdir], workdir="/")

        if output["exit_code"] != 0:
            print(output["errors"], file=sys.stderr)
            raise NotADirectoryError(
                f"Invalid workdir: '{self.workdir}' does not exist"
            )

    def exec_command(
        self,
        command: str | list[str],
        workdir=None,
        timeout: int = 5,
        max_bytes: int = 10_000,
    ) -> dict[str, str | int]:
        """
        Execute the given command inside the container object,
        with a timeout, and a maximum byte to output.

        command can be:
                - a list: executed directly, every element is passed as-is
                  to the program (no shell, so no quoting/escaping issues).
                - a string: executed with bash -c (pipes, &&, globs...).
                  Any user value inside it must be wrapped with shlex.quote().
        """
        if not workdir:
            workdir = self.workdir

        if isinstance(command, str):
            command = ["/bin/bash", "-c", command]

        api = self.client.api
        exec_id = api.exec_create(
            self.container.id,
            cmd=["timeout", "--kill-after=5", str(timeout), *command],
            workdir=workdir,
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

        return {"output": stdout, "errors": stderr, "exit_code": exit_code}

    def shutdown_container(self):
        """stop then remove the running conrainer"""
        self.container.remove(force=True)


# # test
# if __name__ == "__main__":
# 	try:
# 		manager = DockerManager('swebench/sweb.eval.x86_64.sympy_1776_sympy-23534:latest')
# 		print(manager.exec_command("yes"))
# 	finally:
# 		manager.shutdown_container()
