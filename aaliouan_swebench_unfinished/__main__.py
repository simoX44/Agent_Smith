from .parsing import parse_agent_args, parse_task_file
from .swebench_input import Args
from .docker_manager import DockerManager
from .agent_loop import SWEBenchAgentLoop
import dotenv


def start():
	args: Args = parse_agent_args(program_name="aaliouan_swebench_unfinished")
	task = parse_task_file(args.task_file)

	# pull the image now, so it won't take long to run the container later
	DockerManager.pull_image(task.docker_image)

	env_loaded = dotenv.load_dotenv("aaliouan_swebench_unfinished/.env")
	if not env_loaded:
		raise FileNotFoundError("Error: No .env file found")

	agent_loop = SWEBenchAgentLoop(args.model_name, args.provider_url)
	agent_loop.run_task_from_file(args.task_file, args.output)



if __name__ == "__main__":

	# # commented during test, so we can clearly see errors
	# try:
	# 	start()
	# except Exception as e:
	# 	print(f"\n{e}")
	start()
