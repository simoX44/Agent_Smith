from .provider import get_provider
from .parsing import get_api_key
from .task_input import SWEBenchTaskInput
from .extractor import extract_code


def main_loop(args, task_file: SWEBenchTaskInput):

	api_keys = get_api_key(args.provider_url)
	provider = get_provider(args.model_name, args.provider_url, api_keys)

	#sandbox = Sandbox(stdio=f"python swe_bench_server.py --transport stdio --task-file {args.task_file}")


	max_iterations = 30
	timeout = 900
	max_input_tokens = 300000
	max_output_tokens = 10000

	prompt = "Write a python code that print hello world into the terminal."

    # model answer
	answer = provider.answer(prompt)
	print(answer)

    # code and/or tool calls extraction
	code = extract_code(answer)
	print(code)

	# 	observation = sandbox.run_code(code)
	# 	if observation["end"] == True:
	# 		return
	# 	else:
	# 		continue
