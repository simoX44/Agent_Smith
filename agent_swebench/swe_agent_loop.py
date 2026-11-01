from agent import (SWEBenchTaskInput,
                   extract_code, parse_task_file,
                   StepMetrics, SolutionOutput, ExtractorOutput,
                   get_provider, ProviderOutput)

from sandbox.sandbox import Sandbox
from sandbox.config import SandboxConfig, SandboxResult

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
You are an autonomous software engineer. Your job is to fix a GitHub issue
in a Python repository.
The repository is checked out at /testbed, and its dependencies
are already installed.
## How you work
You work in steps. In each step you must write:
1. Your thoughts, what you are doing this step, and why.
2. Exactly ONE Python code block (```python ... ```) that performs the action.
3. Terminate your turn after each step that you did. Meaning that after each
   code block written you must stop the generation!

Your code runs in a restricted Python sandbox.
This sandbox is NOT the repository machine.
You cannot import modules or access files, the network, or a shell directly.
You interact with the repository ONLY through the tool functions listed below.
Call them like normal Python functions, and use print()
on any result you want to see.

After each step, you receive an
"Observation:" message with the printed output or the error of your code.
Never guess or invent an observation. Wait for it.

## Sandbox Instructions
"""

WORKFLOW = """
## Recommended workflow
1. Explore: Find the files and functions related to the issue
 (list_directories, list_files, search_code,
 search_function_or_class_definition_in_code, find_references).
 Prefer searching for patterns to reading whole large files.
2. Understand: Read the relevant code with read_file before you
 change anything.
3. Reproduce: Use run_tests tool to understand the problem.
4. Fix: make the smallest change that solves the issue, with edit_file.
5. Verify: After your fixes, only use run_tests() tool to test your changes.
6. Finish: Call final_answer(get_patch()) in one iteration.

## Rules
- Before you edit, read the exact current text.
 With edit_file, old_str must match the file exactly and appear only once,
 so include enough surrounding lines to make it unique.
- Do NOT modify or delete existing test files. Fix the source code instead.
- Keep changes minimal. Don't reformat code, rename things, or refactor
 anything that is unrelated to the issue.
- Don't install packages. Don't start servers or interactive programs.
- Keep tool output small. Search first, then read only what you need.
 Output of list_files can be very long, prioritize specific directories.

- When calling a tool, write the name of each argument then it's value
 ex: read_file(filename="file_to_read", pattern="pattern_to_search")
 the sandbox won't answer if you don't

- If you want to see the output and/or error of you tool calls,
 use the print() function on them
 ex: print(read_file(filename="file_to_read", pattern="pattern_to_search"))
- If a tool returns an error, read it and adapt.
 Don't repeat the exact same failing call.
- Do never use your own tests. Only use run_tests() tool!
- Do never search for tests in the repository. Only use run_tests() tool!
- If run_tests pass, use final answer immediately!
 Call it in its own step with the get_patch.
 example: final_answer(get_patch())

## Example of one step
```python
print(edit_file(filepath="/testbed/new_sum", old_str=\"\"\"\tdef new_sum():\n\t\t
return 5\"\"\", new_str=\"\"\"\tdef new_sum(a:int, b:int):\n\t\treturn a + b\"\"\"))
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
                 mcp_stdio="uv run python -m mcp_tools_swebench "
                            f"--transport stdio --task-file {task_file}")
        self.sandbox.start()

    def _init_context(self, task: SWEBenchTaskInput) -> list[dict[str, str]]:
        # use self.task.problem_statement and self.task.hints if there is any.
        system_prompt = (f"{SYSTEM_INSTRUCTIONS}{self.sandbox.get_manual()} "
                         f"{WORKFLOW}")

        user_prompt = (f"User requeste: {task.problem_statement}\n"
                       f"hints: {task.hints_text}" if task.hints_text else "")

        self.context = [{
            "role": "system",
            "content": system_prompt,
        },
        {
            "role": "user",
            "content": user_prompt,
        }]

    def _update_context(self, model_answer: ProviderOutput, observation: SandboxResult) -> None:
        # We can give this format to the model directly, it handles it.
        self.context.extend([{
            "role": "assistant",
            "content": f"Thought:\n{model_answer.thought}\n\n"
                       f"Action:\n{model_answer.content}"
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
                llm_output=f"{model_response.thought}\n\n{model_response.content}",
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
        observation = SandboxResult(status='error')

        for i in range(1, 31):
            try:
                model_answer = self.provider.answer(self.context)
                code = extract_code(model_answer.content)
                if code.result:
                    observation = self.sandbox.run(code.result)
                if code.error:
                    observation.stderr += f"\n error while parsing code: {code.error}"
                if observation.error:
                    observation.stderr += ("error found in the answered "
                                           f"code: {observation.error.message}")

                self._update_steps(i, model_answer, code, observation)
                self._update_context(model_answer, observation)
                self._update_data(model_answer)

                print(f"{bcolors.OKBLUE} {self.context[-2]['content']} {bcolors.ENDC}")
                print(f"{bcolors.OKCYAN} {code.result} {bcolors.ENDC}")
                print(f"{bcolors.OKGREEN} {observation.stdout} {bcolors.ENDC}")
                print(f"{bcolors.WARNING} {observation.stderr} {bcolors.ENDC}")

                if observation.final_answer:
                    self.data.finished_task = True
                    break
            except Exception as e:
                error = str(e)
                raise e
                break

        return SolutionOutput(
            task_id=task.instance_id,
            benchmark="swebench",
            success=self.data.finished_task,
            solution=observation.stdout,    # will be changed, just test for now
            system_prompt=self.context[0]["content"],
            iterations=i,
            total_requests=self.data.total_requests,
            total_input_tokens=self.data.total_input_tokens,
            total_output_tokens=self.data.total_output_tokens,
            total_time_seconds=int(time.monotonic() - self.data.start_time),
            steps=self.steps,
            error=error
        )

    # max_input_tokens = 300000
    # max_output_tokens = 10000
