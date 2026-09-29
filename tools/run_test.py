from agent.models import MBPPTaskInput
import builtins

def run_test(solution: str, task_input: MBPPTaskInput) -> dict:
    """ Run the MBPP tests against the solution code.
    Args:
        solution (str): The Python solution code to test.
        task_input (MBPPTaskInput): The MBPP task input containing test cases."""

    result = []
    namespace = {"__builtins__": builtins }

    for imp in task_input.test_imports:
        try:
            exec(imp, namespace)
        except Exception as e:
            return {"content": [{"type": "text", "text": f"Error in import: {e}"}]}

    try:
        exec(solution, namespace)
    except Exception as e:
        return {"content": [{"type": "text", "text": f"Error in solution: {e}"}]}
        
    for test in task_input.test_list:
        try:
            exec(test, namespace)
            result.append(f"PASS: {test}")
        except AssertionError:
            result.append(f"FAIL: {test}")
        except Exception as e:
            result.append(f"ERROR: {test} - {e}")


    return {"content": [{"type": "text", "text": "\n".join(result)}]}

