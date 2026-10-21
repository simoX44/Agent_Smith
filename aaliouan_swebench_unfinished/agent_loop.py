from .provider import get_provider, ProviderOutput
from .swebench_input import SWEBenchTaskInput
from .extractor import extract_code, ExtractorOutput
from sandbox.sandbox import Sandbox
from sandbox.config import SandboxConfig, SandboxResult
from .parsing import parse_task_file

from .step_metric import StepMetrics
from .solution_output import SolutionOutput

from dataclasses import dataclass
import time
import json


class bcolors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKCYAN = '\033[96m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'



SYSTEM_INSTRUCTIONS = """
## How you work
You work in steps. In each step you must write:
1. A short "Thought:" that explains what you want to learn or change, and why.
2. Exactly ONE Python code block (```python ... ```) that performs the action.

Your code runs in a restricted Python sandbox. This sandbox is NOT the repository machine. You cannot import modules or access files, the network, or a shell directly. You interact with the repository ONLY through the tool functions listed below. Call them like normal Python functions, and use print() on any result you want to see.

After each step, you receive an "Observation:" message with the printed output or the error of your code. Never guess or invent an observation. Wait for it.

## Sandbox Instructions
"""

WORKFLOW = """
## Recommended workflow
1. Explore: find the files and functions related to the issue (list_files, search_code, search_function_or_class_definition_in_code, find_references). Prefer searching to reading whole large files.
2. Understand: read the relevant code with read_file before you change anything.
3. Reproduce: if possible, confirm the bug with run_command or run_tests.
4. Fix: make the smallest change that solves the issue, with edit_file.
5. Verify: run the relevant tests with run_tests. If they fail, read the error and keep iterating.
6. Finish: call final_answer("<one-sentence summary of the fix>").

## Rules
- Before you edit, read the exact current text. With edit_file, old_str must match the file exactly and appear only once, so include enough surrounding lines to make it unique.
- Do NOT modify or delete existing test files. Fix the source code instead.
- Keep changes minimal. Don't reformat code, rename things, or refactor anything that is unrelated to the issue.
- Don't install packages. Don't start servers or interactive programs.
- Keep tool output small. Search first, then read only what you need.
- If a tool returns an error, read it and adapt. Don't repeat the exact same failing call.
- You don't need to produce a diff. Your changes in /testbed are collected automatically when you finish.
- Call final_answer only after you have verified your fix. Call it alone, in its own step.

## Example of one step
Thought: I need to find where the function mentioned in the issue is defined.
```python
print(search_function_or_class_definition_in_code("parse_header"))
```
"""


@dataclass
class RequestData:
	finished_task: bool = False
	total_requests: int = 0
	total_input_tokens: int = 0
	total_output_tokens: int = 0
	start_time: float = time.monotonic()


class SWEBenchAgentLoop:
	def __init__(self, model_name: str, provider_url: str):
		self.provider = get_provider(model_name, provider_url)
		self.data = RequestData()
		self.steps = []

	def _init_sandbox(self, task_file: str) -> None:
		self.sandbox = Sandbox(config=SandboxConfig(),
				 mcp_stdio="uv run python -m aaliouan_swebench_unfinished.swebench_server "
				 		   f"--transport stdio --task-file {task_file}")
		self.sandbox.start()

	def _init_context(self, task: SWEBenchTaskInput) -> list[dict[str, str]]:
		# use self.task.problem_statement and self.task.hints if there is any.
		system_prompt = ("You are an autonomous software engineer. "
						 "Your job is to fix a GitHub issue in a Python "
						 "repository.\n"
						 f"The repository is checked out at {task.repo}, "
						 "and its dependencies are already installed.]\n\n "
						 f"{SYSTEM_INSTRUCTIONS}{self.sandbox.get_manual()} "
						 f"{WORKFLOW}")

		user_prompt = f"User requeste: {task.problem_statement}\n\
					  {f'hints: {task.hints_text}' if task.hints_text else ''}"

		self.context = [{
			"role": "system",
			"content": system_prompt,
		},
		{
			"role": "user",
			"content": user_prompt,
		}]

	def _update_context(self, model_answer: str, observation: SandboxResult) -> None:
		# We can give this format to the model directly, it handles it.
		self.context.extend([{
			"role": "assistant",
			"content": model_answer
		},
		{
			"role": "user",
			"content": f"output: {observation.stdout}\n\n"
					   f"errors: {observation.stderr}"
		}])

	def _update_steps(self, index: int,
				   model_response: ProviderOutput,
				   code: ExtractorOutput, observation: SandboxResult) -> None:
		self.steps.append(
			StepMetrics(
				step=index,
				input_tokens=model_response.input_tokens,
				output_tokens=model_response.output_tokens,
				request_time_ms=model_response.request_time_ms,
				api_url=self.provider.url,
				model_name=self.provider.model_name,
				llm_output=model_response.content,
				sandbox_input=code.result,
				sandbox_output="\n".join([observation.stdout, observation.stderr]),
				retries=model_response.retries
			)
		)

	def _update_data(self, model_answer: ProviderOutput):
		self.data.total_input_tokens += model_answer.input_tokens
		self.data.total_output_tokens += model_answer.output_tokens
		self.data.total_requests += model_answer.retries + 1

	def run_task_from_file(self,
						task_file: str,
						output_file: str) -> SolutionOutput:
		"""Run the MBPP agent on a task loaded from a JSON file."""

		task: SWEBenchTaskInput = parse_task_file(task_file)
		print(f"Loaded task: {task.instance_id}")

		try:
			self._init_sandbox(task_file)
			self._init_context(task)
			solution: SolutionOutput = self.run(task)
		finally:
			self.sandbox.close()

		# Write the solution to the output JSON file
		with open(output_file, "w") as f:
			json.dump(solution.model_dump(), f, indent=4)
			print(f"solution has been put in {output_file}")

		return solution

	def run(self, task: SWEBenchTaskInput):
		error = ""

		for i in range(1, 11):
			try:
				model_answer = self.provider.answer(self.context)
				code = extract_code(model_answer.content)
				if code.result:
					observation = self.sandbox.run(code.result)
				if code.error:
					observation.stderr += f"\n error while parsing code: {code.error}"
				
				print(f"{bcolors.OKBLUE} {model_answer.content} {bcolors.ENDC}")
				print(f"{bcolors.OKCYAN} {code.result} {bcolors.ENDC}")
				print(f"{bcolors.OKGREEN} {observation.stdout} {bcolors.ENDC}")
				print(f"{bcolors.WARNING} {observation.stderr} {bcolors.ENDC}")

				self._update_steps(i, model_answer, code, observation)
				self._update_context(model_answer.content, observation)
				self._update_data(model_answer)
				if observation.final_answer:
					self.data.finished_task = True
					break
			except Exception as e:
				error = str(e)
				break

		return SolutionOutput(
			task_id=task.instance_id,
			benchmark="swebench",
			success=self.data.finished_task,
			solution=self.sandbox.run("get_patch()").stdout,    # will be changed, just test for now
			system_prompt=self.context[0]["content"],
			iterations=1,
			total_requests=self.data.total_requests,
			total_input_tokens=self.data.total_input_tokens,
			total_output_tokens=self.data.total_output_tokens,
			total_time_seconds=int(time.monotonic() - self.data.start_time),
			steps=self.steps,
			error=error
		)

	# max_iterations = 30
	# max_input_tokens = 300000
	# max_output_tokens = 10000
