from .parsing import parse_task_file, parse_agent_args, get_api_key
from .provider import get_provider
from .agent_loop import main_loop
from .docker_manager import DockerManager


def start():
	args = parse_agent_args("agent_swebench")
	
	task_file = parse_task_file(args.task_file)

	api_keys = get_api_key(args.provider_url)
	provider = get_provider(args.model_name, args.provider_url, api_keys)

	# pull the image now, so it won't take long to run the container later
	DockerManager.pull_image(task_file.docker_image)

	main_loop(provider)


if __name__ == "__main__":
	start()
