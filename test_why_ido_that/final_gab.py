#uv run python - <<'PY'
from sandbox.config import SandboxConfig
from sandbox.sandbox import Sandbox

cases = [
    (
        "Direct access",
        "print(final_answer.__globals__)",
    ),
    (
        "Indirect access",
        """
import operator

read_globals = operator.attrgetter("__globals__")
namespace = read_globals(final_answer)
print("Private answer state accessible:", "_answer_state" in namespace)
""",
    ),
]

sandbox = Sandbox(SandboxConfig())

try:
    sandbox.start()

    for label, code in cases:
        result = sandbox.run(code)
        print(label)
        print(result.model_dump_json())
finally:
    sandbox.close()
#PY
