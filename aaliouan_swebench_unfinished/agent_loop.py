from .provider import get_provider
from .parsing import get_api_key
from .swebench_input import SWEBenchTaskInput, Args
from .extractor import extract_code
from sandbox.sandbox import Sandbox
from sandbox.config import SandboxConfig


def main_loop(args: Args, task_input: SWEBenchTaskInput):

	# api_keys = get_api_key(args.provider_url)
	# provider = get_provider(args.model_name, args.provider_url, api_keys)

	sandbox = Sandbox(config=SandboxConfig(),
				   mcp_stdio="uv run python -m aaliouan_swebench_unfinished.swebench_server "
				   			 f"--transport stdio --task-file {args.task_file}")
	sandbox.start()

	# max_iterations = 30
	# timeout = 900
	# max_input_tokens = 300000
	# max_output_tokens = 10000

	# prompt = "Write a python code that print hello world into the terminal."

    # # model answer
	# answer = provider.answer(prompt)
	# print(answer)

    # # code and/or tool calls extraction
	# code = extract_code(answer)
	# print(code)

    # sandbox execution and output
	out = sandbox.run('talk(name="kane")')
	sandbox.close()

	print(out)
