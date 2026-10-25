import re
import json
from agent_mbpp.llm import LLM, LLMResult
from agent_mbpp.models import MBPPTaskInput, SolutionOutput, StepMetrics
from agent_mbpp.parsing import load_task, Args
from sandbox.sandbox import Sandbox, SandboxResult, SandboxConfig
from agent_mbpp.prompts import SYSTEM_PROMPT_MBPP
from agent_mbpp.error import SandboxError
from typing import List, Optional


# ANSI Color Codes
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
RESET = "\033[0m"


class MBPPAgent:
    def __init__(self,
                 model_name: str,
                 provider_url: str,
                 api_keys: dict,
                 args: Optional[Args] = None):
        self.llm: LLM = LLM(model_name=model_name,
                            provider_url=provider_url,
                            api_keys=api_keys)
        self.user_context: str = ""
        self.step_counter: int = 0
        self.steps: List[StepMetrics] = []
        self.args: Args = args
        self.sanbox = self._init_sandbox()

    def _init_sandbox(self) -> Sandbox:
        # try:
        print(f"{BLUE}Initializing Sandbox...{RESET}")
        conf = SandboxConfig()
        sandbox = Sandbox(
            config=conf,
            mcp_stdio=self.args.mcp_stdio if self.args else None,
            mcp_server=self.args.mcp_server if self.args else None)
        sandbox.start()
        return sandbox
        # except Exception as e:
        #     raise SandboxError(f"Failed to initialize Sandbox. Error: {e}")

    def run_task_from_file(self,
                           task_file: str,
                           output_file: str) -> SolutionOutput:
        """Run the MBPP agent on a task loaded from a JSON file."""
        task: MBPPTaskInput = load_task(task_file)
        print(f"Loaded task: {task.task_id}")
        solution: SolutionOutput = self.run(task)
        # # Write the solution to the output JSON file
        with open(output_file, "w") as f:
            json.dump(solution.model_dump(), f, indent=4)
            print(f"solution has been put in {output_file}")
        return solution

    def _init_user_context(self, task: MBPPTaskInput) -> None:
        tests = "\n".join(task.test_list)
        self.user_context = (
            f"{task.task_definition}\n\n"
            f"Function Signature: {task.function_definition}\n\n"
            f"Your task is to implement minimal function that satisfies the following tests:\n{tests}")
        print(f"{YELLOW}Initialized user context:\n{self.user_context}{RESET}")

    def update_steps(self,
                     code: str,
                     model_response: LLMResult,
                     sandbox_result: SandboxResult) -> None:
        self.step_counter += 1
        step = StepMetrics(
            step=self.step_counter,
            input_tokens=model_response.input_tokens,
            output_tokens=model_response.output_tokens,
            request_time_ms=model_response.request_time_ms,
            api_url=self.llm.provider_url,
            model_name=self.llm.model_name,
            llm_output=model_response.content,
            sandbox_input=code,
            sandbox_output=sandbox_result.stdout,
            retries=0
        )
        self.steps.append(step)

    def _update_user_context(self,
                             code: str,
                             result: SandboxResult) -> None:
        new_context = (
            f"{self.user_context}"
            f"\n\nCode Extracted: {code}"
            f"\n\nSandbox Output: {str(result)}"
        )
        self.user_context = new_context
        # print(f"{YELLOW}UPDATED PROMPT: \n{self.user_context}{RESET}")

    @staticmethod
    def extract_code(text: str) -> str:
        match = re.search(r"```(?:py|python)?\s*\n(.*?)\n?```", text, re.DOTALL)
        return match.group(1).strip() if match else None

    def run(self, task: MBPPTaskInput) -> SolutionOutput:
        """Run the MBPP agent on a given task."""
        # Prepare the messages for the LLM
        self._init_user_context(task)
        # print(f"SYSTEM: {YELLOW}{SYSTEM_PROMPT_MBPP}\n\n{self.sanbox.get_manual()}{RESET}")
        # print(f"USER: {YELLOW}{SYSTEM_PROMPT_MBPP}\n\n{self.user_context}{RESET}")
        i = 0
        for n in range(10):
            messages = [
                {"role": "system",
                 "content": SYSTEM_PROMPT_MBPP},
                {"role": "user",
                 "content": self.user_context},
            ]

            # Generate a solution using the LLM
            llm_response: LLMResult = self.llm.send_request(messages, 4000)
            print(f"{RED}====================================================={RESET}")
            print(f"{BLUE}LLM Response: {llm_response}{RESET}")
            # print(f"\nLLM Result: {llm_response}")
            code = self.extract_code(llm_response.content)
            print(f"{YELLOW}Extracted Code:\n{code}{RESET}")
            # print(f"\nCode Extracted: {code}")
            result: SandboxResult = self.sanbox.run(code)
            print(f"{GREEN}Sandbox Result: {result}{RESET}")
            print(f"{RED}====================================================={RESET}")
            # print(f"\nSandbox Result{result}")
            self.update_steps(code, llm_response, result)
            self._update_user_context(code, result)
            if result.final_answer:
                i = n
                break

        # print(f"{GREEN} {self.steps}{RESET}")

        solution = SolutionOutput(
            task_id=str(task.task_id),
            benchmark="mbpp",
            success=True,
            solution=result.stdout.strip(),
            system_prompt=SYSTEM_PROMPT_MBPP,
            iterations=i,
            total_requests=i,
            total_input_tokens=sum([step.input_tokens for
                                    step in self.steps]),
            total_output_tokens=sum([step.output_tokens for
                                     step in self.steps]),
            total_time_seconds=sum([step.request_time_ms for
                                    step in self.steps]),
            steps=self.steps
        )

        return solution
