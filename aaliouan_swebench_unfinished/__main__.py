from .parsing import parse_task_file, parse_agent_args, get_api_key
from .agent_loop import main_loop
from .docker_manager import DockerManager
import dotenv


def start():
	args = parse_agent_args("aaliouan_swebench_unfinished")
	task_file = parse_task_file(args.task_file)

	# pull the image now, so it won't take long to run the container later
	DockerManager.pull_image(task_file.docker_image)
	dotenv.load_dotenv("aaliouan_swebench_unfinished/.env")

	main_loop(args, task_file)


if __name__ == "__main__":
	start()
