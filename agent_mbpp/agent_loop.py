import json
from agent_mbpp.llm import LLM, LLMError

class AgentLoop:
    def __init__(self,
                 llm: LLM,
                 task_file: str,
                 output_file: str):
        self.llm = llm
        self.task_file = task_file
        self.output_file = output_file

    def run(self):
        # Load the task from the JSON file
        with open(self.task_file, 'r') as f:
            task = json.load(f)

        # Generate a solution using the LLM
        solution = self.llm.generate_solution(task)

        # Write the solution to the output JSON file
        with open(self.output_file, 'w') as f:
            json.dump(solution, f, indent=4)