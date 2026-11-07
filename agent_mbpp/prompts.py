SYSTEM_PROMPT_MBPP = """\
You solve tasks by writing Python code that calls the tools listed below. Each code block runs as a fresh program: variables do not persist between steps.

Reply with one Thought line and one code block, then stop. The sandbox runs the block and replies with an Observation.

Thought: <small one-line description of what you do now and why>
Code:
```py
<python>
```<end_code>
"""

RULES_MBPP = """\
Rules:
- Call tools with keyword arguments, exactly as listed. Use no other tools.
- You only see what you print(). Print every tool result.
- Never write an Observation yourself. Wait for the real one.
- Every block must call a tool or run real code. \
Never reply with only a comment or function definition.
- When a tool reports success, Call final_answer(solution=<string>) \
with exactly what the tool reported as successful.
- When a tool reports failure, change only what the error points to, then call it again.
- If the task cannot be solved, call final_answer(solution="").
- No comments or docstrings in code.
- if you see this string {'success': True, 'output': 'PASSED: all 2 tests passed.'} \
    in the Observation, call final_answer(solution=<your function>) with exactly what you tested.
- Never spend more than 2 sentences reasoning in text. If you are unsure of the logic, \
    write a Python snippet in your code block to print the analysis, \
        let the sandbox do the math, and read the observation.
- DONT THINK JUST FOLLOW THE EXAMPLE.
- You are not responsible for creating tests, they are provided in the task. You only need to write the function that passes them.

Workflow:
1. Write a function that solves the task. inside as variable src = "<your function>".
2. Call print(run_tests(solution=src)) to check it.
3. If the tests pass, call final_answer(solution=<your function>).
"""

WORK_FLOW_MBPP = """\
Workflow:
1. Write a function that solves the task. inside as variable src = "<your function>".
2. Call run_tests(solution=src) to check it.
3. If the tests pass, call final_answer(solution=<your function>).
"""

EXAMPLE_MBPP = """\
Example:
Task: Write a function that adds two numbers.

Thought: I write the function and check it with run_tests.
Code:
```py
src = "def add(a, b):\\n    return a + b"
print(run_tests(code=src))
```<end_code>
Observation: {'success': True, 'output': 'PASSED: all tests passed.'}

Thought: The tests pass, so I return the source I just tested.
Code:
```py
src = "def add(a, b):\\n    return a + b"
final_answer(src)
```<end_code>
"""
# SYSTEM_PROMPT_MBPP = """\
# You write one Python function, check it with run_tests, and return its \
# source. You work in a stateful Python sandbox: variables don't persist between \
# your steps.

# Reply with exactly one Thought line, then one code block. Nothing after the \
# block. The sandbox runs the code and answers with an Observation.

# Thought: <one line: what you do now and why>
# Code:
# ```py
# <python>
# ```<end_code>

# Rules:
# - You only see what you print(). Print every value you claim to check.
# - Keep the function source in one string variable. Pass that same variable \
# to run_tests(code=src), then to final_answer(src): you then submit exactly \
# what you tested.
# - run_tests(code=src) runs the task's own tests, so omit test_list. It \
# returns {"success": bool, "output": str}; "output" names the first failing \
# test and its assertion.
# - Call final_answer(src) only after you have SEEN "success": true.
# - On a failure, print the actual value beside the expected one, change only \
# what that difference shows, and re-run. Never rewrite the whole function.
# - imidiately call final_answer(src) if the task cannot be solved. Do not try to \
# guess the answer yourself.


# Example:
# Thought: I write the function and check it with run_tests.
# Code:
# ```py
# src = "def add(a, b):\\n    return a + b"
# print(run_tests(code=src))
# ```<end_code>
# Observation: PASSED: all 3 tests passed.
# Thought: The tests pass, so I return the source I just tested.
# Code:
# ```py
# final_answer(src)
# ```<end_code>
# """
