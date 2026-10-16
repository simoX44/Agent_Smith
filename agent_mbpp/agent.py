import json
import re
from agent_mbpp.llm import LLM, LLMResult
from agent_mbpp.models import MBPPTaskInput, SolutionOutput
from agent_mbpp.parsing import load_task
from sandbox.sandbox import Sandbox, SandboxResult, SandboxConfig
from agent_mbpp.prompts import SYSTEM_PROMPT_MBPP


class MBPPAgent:
    def __init__(self,
                 model_name: str,
                 provider_url: str,
                 api_keys: dict):
        self.llm: LLM = LLM(model_name=model_name,
                            provider_url=provider_url,
                            api_keys=api_keys)
        self.sanbox = self._init_sandbox()

    def _init_sandbox(self) -> Sandbox:
        conf = SandboxConfig()
        sandbox = Sandbox(
            config=conf,
            mcp_stdio="python3 mcp_tools_mbpp.py cache/mbpp_task.json")
        sandbox.start()
        return sandbox

    def run_task_from_file(self,
                           task_file: str,
                           output_file: str) -> SolutionOutput:
        """Run the MBPP agent on a task loaded from a JSON file."""
        task: MBPPTaskInput = load_task(task_file)
        print(f"Loaded task: {task.task_id}")
        solution: SolutionOutput = self.run(task)
        # print(f"Solution found: {solution}")
        # with open(output_file, "w") as f:
        #     json.dump(solution.model_dump(), f, indent=4)
        #     print(f"solution has been put in {output_file}")
        return solution

    def _build_user_prompt(self, task: MBPPTaskInput) -> str:
        tests = "\n".join(task.test_list)
        return (f"{task.task_definition}\n\n"
                f"Function Signature: {task.function_definition}\n\n"
                f"Your sulution mist pass these tests:\n{tests}")

    @staticmethod
    def extract_code(text: str) -> str:
        match = re.search(r"```(?:py|python)?\s*\n(.*?)\n?```", text, re.DOTALL)
        return match.group(1).strip() if match else None

    def run(self, task: MBPPTaskInput) -> SolutionOutput:
        """Run the MBPP agent on a given task."""
        # Prepare the messages for the LLM
        user_prompt = self._build_user_prompt(task)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT_MBPP},
            {"role": "user", "content": user_prompt},
        ]

        # Generate a solution using the LLM
        solution: LLMResult = self.llm.send_request(messages, 2000)
        print(solution)
        code = self.extract_code(solution.content)
        print(f"Code: {code}")
        result = self.sanbox.run(code)
        print(result)

        # # Write the solution to the output JSON file
        # with open(self.output_file, "w") as f:
        #     json.dump(solution, f, indent=4)
