from .parsing import get_args
from .agent_loop import main_loop
from .docker_manager import DockerManager
import dotenv


def start():
	task, args = get_args(program_name="aaliouan_swebench_unfinished")

	# pull the image now, so it won't take long to run the container later
	DockerManager.pull_image(task.docker_image)
	
	env_loaded = dotenv.load_dotenv("aaliouan_swebench_unfinished/.env")
	if not env_loaded:
		raise FileNotFoundError("Error: No .env file found")

	main_loop(args, task)


if __name__ == "__main__":

	# # commented during test, so we can clearly see errors
	# try:
	# 	start()
	# except Exception as e:
	# 	print(f"\n{e}")
	start()
