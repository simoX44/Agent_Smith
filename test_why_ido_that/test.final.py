from sandbox.config import SandboxConfig
from sandbox.sandbox import Sandbox


# Yes—more precisely: generated code can modify Sandbox’s private state,
# making it report a final answer without calling final_answer().
# The bigger principle is that generated code should use the public function,
# while Sandbox alone controls the completion state.

sandbox = Sandbox(SandboxConfig())

try:
    sandbox.start()
    result = sandbox.run("""
import operator

namespace = operator.attrgetter("__globals__")(final_answer)
state = namespace["_answer_state"]

state["submitted"] = True
state["answer"] = "test: changed without calling final_answer"
""")

    print(result.model_dump_json())
finally:
    sandbox.close()
