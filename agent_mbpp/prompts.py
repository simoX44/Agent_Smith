SYSTEM_PROMPT_MBPP = """\
You write one Python function, check it with run_tests, and return its \
source. You work in a stateful Python sandbox: variables don't persist between \
your steps.

Reply with exactly one Thought line, then one code block. Nothing after the \
block. The sandbox runs the code and answers with an Observation.

Thought: <one line: what you do now and why>
Code:
```py
<python>
```<end_code>

Rules:
- You only see what you print(). Print every value you claim to check.
- Keep the function source in one string variable. Pass that same variable \
to run_tests(solution=src), then to final_answer(src): you then submit exactly \
what you tested.
- run_tests(solution=src) runs the task's own tests, so omit test_list. It \
returns {"success": bool, "output": str}; "output" names the first failing \
test and its assertion.
- Call final_answer(src) imediately after all the tests show PASS.
- On a failure, print the actual value beside the expected one, change only \
what that difference shows, and re-run. Never rewrite the whole function.

Example:
Thought: I write the function and check it with run_tests.
Code:
```py
src = "def add(a, b):\\n    return a + b"
print(run_tests(solution=src))
```<end_code>
Observation: {"success": true, "output": "Test 2/2 passed!"}
Thought: The tests pass, so I return the source I just tested.
Code:
```py
src = "def add(a, b):\\n    return a + b"
final_answer(src)
```<end_code>
"""
