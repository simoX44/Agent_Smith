import json
import os
import resource
import sys
from contextlib import redirect_stdout, redirect_stderr

from agent.models import MBPPTaskInput
from tools.run_test import _execute_tests


def main() -> None:
    """Read a task, apply worker limits, and write one JSON result."""
    try:
        payload = json.load(sys.stdin)
        task = MBPPTaskInput.model_validate(payload["task"])

        memory_limit = 512 * 1024 * 1024
        resource.setrlimit(
            resource.RLIMIT_AS,
            (memory_limit, memory_limit),
        )

        # Cap regular-file writes, including captured worker output.
        file_limit = 1024 * 1024
        resource.setrlimit(
            resource.RLIMIT_FSIZE,
            (file_limit, file_limit),
        )

        # Candidate prints must not corrupt the JSON response on stdout.
        with open(os.devnull, "w") as sink:
            with redirect_stdout(sink), redirect_stderr(sink):
                result = _execute_tests(payload["solution"], task)

    except (Exception, SystemExit, KeyboardInterrupt) as e:
        result = {
            "content": [{
                "type": "text",
                "text": f"Worker error: {type(e).__name__}: {e}",
            }]
        }

    print(json.dumps(result))



if __name__ == "__main__":
    main()
