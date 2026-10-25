from agent.models import MBPPTaskInput
import builtins
import tempfile
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


def run_test(
    solution: str,
    task_input: MBPPTaskInput,
    *,
    timeout_seconds: float = 5.0,
) -> dict[str, Any]:
    """Run a bounded test worker and return MCP-style text feedback."""
    def error(message: str) -> dict[str, Any]:
        """Return one error message in an MCP content dictionary."""
        return {"content": [{"type": "text", "text": message}]}

    payload = {
        "solution": solution,
        "task": task_input.model_dump(),
    }
    output_limit = 65536

    with tempfile.TemporaryFile() as output:
        try:
            completed = subprocess.run(
                [sys.executable, "-m", "tools.mbpp_worker"],
                input=json.dumps(payload),
                text=True,
                stdout=output,
                stderr=subprocess.DEVNULL,
                cwd=Path(__file__).resolve().parents[1],
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired:
            return error(
                f"Tests timed out after {timeout_seconds} seconds."
            )
        except OSError as e:
            return error(code
                f"Could not start test worker: {type(e).__name__}: {e}"
            )

        if completed.returncode != 0:
            return error(
                f"Test worker exited with code {completed.returncode}."
            )

        output.seek(0)
        data = output.read(output_limit + 1)  # Extra byte detects an oversized result.

    if len(data) > output_limit:
        return error(
            "Test output exceeded the size limit; result omitted."
        )

    try:
        result = json.loads(data)
    except ValueError:
        return error("Test worker returned invalid JSON.")

    if not isinstance(result, dict) or not isinstance(
        result.get("content"), list
    ):
        return error("Test worker returned an invalid result.")

    return result



def _execute_tests(
    solution: str,
    task_input: MBPPTaskInput,) -> dict[str, Any]:

    """Execute task imports, the solution, and assertions; return feedback."""

    result = []
    namespace = {"__builtins__": builtins }

    for imp in task_input.test_imports:
        try:
            exec(imp, namespace)
        except (Exception, SystemExit, KeyboardInterrupt) as e:
            return {
                "content": [{
                    "type": "text",
                    "text": f"Error in import: {type(e).__name__}: {e}",
                }]
            }
        

    try:
        exec(solution, namespace)
    
    except (Exception, SystemExit, KeyboardInterrupt) as e:
        return {
            "content": [{
                "type": "text",
                "text": f"Error in solution: {type(e).__name__}: {e}",
            }]
        } 
        
    for test in task_input.test_list:
        try:
            exec(test, namespace)
            result.append(f"PASS: {test}")
        except AssertionError:
            result.append(f"FAIL: {test}")
        except (Exception, SystemExit, KeyboardInterrupt) as e:
            result.append(
                f"ERROR: {test} - {type(e).__name__}: {e}"
            ) 


    return {"content": [{"type": "text", "text": "\n".join(result)}]}

