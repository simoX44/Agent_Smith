from .provider import Provider
from parsing import get_api_key


def main_loop(provider: Provider):
	pass
	#sandbox = Sandbox(stdio=f"python swe_bench_server.py --transport stdio --task-file {args.task_file}")


	# max_iterations = 10

	# for i in range(max_iterations):
	# 	# choose a model
	# 	# run the model   <-- handle crash retry or change the tokens
	# 	# return the prompt

	# 	code = extract_code(prompt)

	# 	observation = sandbox.run_code(code)
	# 	if observation["end"] == True:
	# 		return
	# 	else:
	# 		continue
