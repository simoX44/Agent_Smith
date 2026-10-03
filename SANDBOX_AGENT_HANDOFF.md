# Sandbox integration guide for the Agent teammate

This guide describes the current implementation as inspected on 2026-10-03.
The execution API and dynamic manual are ready for Agent integration. Security
hardening is still ongoing; this document does not claim complete isolation.

## 1. Responsibility boundary

```text
Agent loop
    -> extracts generated Python
    -> Sandbox.run(code)
        -> child executes restricted Python
        -> child requests MCP calls through a Pipe
        -> Sandbox parent calls its MCPClient
        -> external MCP server performs the tool action
    <- SandboxResult
    -> logs the result and returns an observation to the LLM
```

Sandbox owns the MCP connection. The Agent imports `Sandbox` and its public
models; it does not import, start, stop, or call `MCPClient`, or use private
Sandbox methods. This ownership follows the subject, V.2, p. 16.

| Sandbox provides | Agent implements |
| --- | --- |
| MCP lifecycle and dynamic tool discovery | Task loading and benchmark setup |
| `get_manual()` for prompt documentation | LLM calls and conversation history |
| Execution and observations | Code extraction and extraction feedback |
| Completion capture through `final_answer()` | Task budgets, metrics, and `SolutionOutput` |
| Child cleanup | Outer shutdown handling and benchmark/container cleanup |

For SWE-bench, decide with the tools teammate who owns Docker preparation and
cleanup. Sandbox currently accepts a server connection; it does not prepare
Docker automatically.

## 2. Imports and public API

```python
from sandbox.config import SandboxConfig, SandboxError, SandboxResult
from sandbox.sandbox import Sandbox
```

```python
Sandbox(
    config: SandboxConfig,
    mcp_stdio: str | None = None,
    mcp_server: str | None = None,
    max_output_bytes: int = 20000,
)

sandbox.start()             # Connect and discover tools.
sandbox.get_manual()        # -> str; call after start().
sandbox.run(code)           # -> SandboxResult; code must be Python.
sandbox.close()             # Release the MCP connection.
```

Pass an instance: `SandboxConfig()`, not the class `SandboxConfig`.
Use one Sandbox per task. Call `start()` once before the loop and `close()` in
an outer `finally`, including when startup fails. `run()` before startup raises
`RuntimeError`.

Do not configure both transports. With neither transport, Python execution and
`final_answer()` still work, but there are no MCP tools. A successful
`close()` followed by `start()` creates a fresh MCPClient; individual MCPClient
instances are single-use.

### stdio setup

Run from the repository root or use absolute server/task paths:

```python
import shlex
import sys
from pathlib import Path

repo = Path.cwd()
task_path = (repo / "task.json").resolve()
server_path = (repo / "mcp_tools_mbpp.py").resolve()

command = shlex.join([
    sys.executable,
    str(server_path),
    str(task_path),
])

sandbox = Sandbox(
    SandboxConfig(),
    mcp_stdio=command,
    max_output_bytes=20000,
)
```

The existing MBPP server requires the task-file argument. The command is split
into executable/arguments by the MCP client; it is not a shell script.

### HTTP setup

```python
sandbox = Sandbox(
    SandboxConfig(),
    mcp_server="http://127.0.0.1:8000/mcp",
)
```

The HTTP server must already be running. URL transport selection currently
uses FastMCP inference; use a Streamable HTTP endpoint and verify it in
integration tests. Sandbox does not launch or own the remote HTTP server.
Both stdio and Streamable HTTP are required by the subject, V.2, p. 15.

### Configuration

```python
config = SandboxConfig(
    authorized_imports=["math", "collections", "collections.*"],
    allowed_directories=["/testbed", "/tmp/agent"],
    max_execution_time_seconds=30,
    max_memory_mb=512,
)
```

JSON loading is straightforward:

```python
config = SandboxConfig.model_validate_json(
    Path("sandbox_template.json").read_text()
)
```

`max_output_bytes` is a Sandbox constructor option, not a SandboxConfig field.
This keeps the supplied subject configuration shape unchanged. It must be
positive. Until configuration validation is completed, also supply positive
execution and memory limits.

Task `test_imports` are statements needed by benchmark tests. They are not the
Sandbox allowlist; do not automatically convert them into `authorized_imports`.

## 3. Build the system prompt from the manual

```python
sandbox.start()
system_prompt = (
    "Solve the provided task using a Thought -> Code -> Observation loop.\n"
    "Return executable Python for each action.\n"
    "Inspect actual observations before deciding what to do next.\n\n"
    + sandbox.get_manual()
)
```

The manual contains current import/directory configuration, limits, namespace
behavior, submission instructions, and discovered tool names, descriptions,
and input schemas. Schema `required` identifies mandatory arguments.

Do not hardcode tool signatures into the Agent. Connecting another server
changes discovery and the manual. Dynamic documentation is required by the
subject, V.2, p. 15. Add task-specific reasoning and output-format instructions
around the manual; it does not replace the complete Agent system prompt.

MCP calls currently require keyword arguments:

```python
result = run_tests(solution="def solve(...): ...")
print(result)
```

`run_tests("...")` is unsupported because wrappers currently accept `**kwargs`.
Tool results are Python return values, not automatic stdout. Use `print()` for
information the LLM needs to see. Do not assume a fixed return type across all
tools: the client returns parsed data when available, otherwise content blocks.

## 4. Understand SandboxResult

| Field | Meaning |
| --- | --- |
| `status` | `ok`, `final_answer`, `error`, `timeout`, `memory_limit`, or `child_crash` |
| `stdout` | Captured generated-code output, possibly truncated |
| `stderr` | Captured generated-code error stream, separate from exceptions |
| `final_answer` | Submitted string, or `None` if no successful submission |
| `error` | Optional SandboxError diagnostic |
| `output_partial` | Execution stopped before normal completion |
| `truncated_streams` | Names of truncated streams: `stdout` and/or `stderr` |

SandboxError contains `kind`, `type`, `message`, and optional `tool_name`.
Kinds are `syntax`, `runtime`, `security`, `mcp`, and `infrastructure`.
MCP-specific classification is not finished: current wrappers convert MCP
failures to RuntimeError, usually reported as `kind="runtime"` without a tool
name. Do not rely on `kind="mcp"` yet.

| Status | Agent action |
| --- | --- |
| `ok` | Feed the observation back and continue; this does not mean tests passed |
| `final_answer` | Record the step, use the answer, and stop |
| `error` | Feed the real diagnostic/output back for correction |
| `timeout` | Explain the execution stopped and output is partial |
| `memory_limit` | Explain the reported memory failure and partial output |
| `child_crash` | Record worker failure; retry/stop according to bounded Agent policy |

Use status for completion. Never parse a printed `final_answer:` marker.
An empty answer string is still a submission: do not use `if result.final_answer`.

`KeyboardInterrupt` and `SystemExit` propagate to the caller after child cleanup;
they are not ordinary error results. Lifecycle errors and some infrastructure
errors can also raise. Handle these at the outer Agent boundary instead of
assuming every call returns a result.

## 5. Observation formatter

This belongs in the Agent layer:

```python
def format_observation(result: SandboxResult) -> str:
    parts = [f"Execution status: {result.status}"]

    if result.stdout:
        parts.append(f"stdout:\n{result.stdout}")
    if result.stderr:
        parts.append(f"stderr:\n{result.stderr}")
    if result.error:
        error = result.error
        parts.append(
            f"{error.kind} error ({error.type}): {error.message}"
        )
    if result.output_partial:
        parts.append("Execution stopped; output is partial.")
    if result.truncated_streams:
        streams = ", ".join(result.truncated_streams)
        parts.append(
            f"Output truncated: {streams}. Only the beginning is shown. "
            "Print a smaller selection or summary."
        )
    if not result.stdout and not result.stderr and result.error is None:
        parts.append("No printed output. Use print() to observe values.")

    return "\n\n".join(parts)
```

Then add it to the LLM conversation, for example:

```python
messages.append({
    "role": "user",
    "content": "Observation:\n" + format_observation(result),
})
```

Adapt message roles to the provider interface. Keep raw LLM responses in history
as appropriate; do not invent tool output. No-code extraction failures and
malformed-code recovery notices must be generated by the extraction/Agent layer.
Explicit feedback requirements are in the subject, V.1, p. 11.

## 6. Completion and namespace decisions

`final_answer()` is always a Sandbox construct, not an MCP tool (subject,
V.2, pp. 13-14). It accepts a string: Python solution source for MBPP, or a patch
for SWE-bench. It normally stops the current code block immediately.

The completion signal inherits from BaseException to avoid accidental capture
by ordinary `except Exception`. Sandbox also records the first valid answer
before raising, so catching the signal and finishing normally does not discard
the submission. A later submission does not overwrite the first.

Timeout/memory-limit results take precedence over recorded completion.
Propagated shutdown exceptions remain shutdown exceptions. A final-answer result
can retain an error diagnostic if code caught the signal and subsequently failed;
log all fields, including on the final step.

Every run currently uses a new child and namespace:

```python
sandbox.run("x = 10")
sandbox.run("print(x)")  # NameError: x does not persist.
```

This decision keeps worker cleanup predictable without namespace serialization.
The Agent retains code/observations in conversation history. MCP-side repository
edits may persist independently. For example, test in one step and submit in the
next by redefining the candidate source in the new code block.

## 7. Runnable MBPP example

Run this from the repository root. The sample source matches the current
`task.json` (task 106); replace it for other tasks. It demonstrates integration,
not an autonomous LLM loop.

```python
import shlex
import sys
from pathlib import Path

from sandbox.config import SandboxConfig
from sandbox.sandbox import Sandbox

repo = Path.cwd()
command = shlex.join([
    sys.executable,
    str(repo / "mcp_tools_mbpp.py"),
    str(repo / "task.json"),
])
sandbox = Sandbox(SandboxConfig(), mcp_stdio=command)
solution = (
    "def add_lists(test_list, test_tup):\n"
    "    return test_tup + tuple(test_list)\n"
)

try:
    sandbox.start()
    manual = sandbox.get_manual()  # Add to the real LLM system prompt.

    test_code = (
        f"candidate = {solution!r}\n"
        "print(run_tests(solution=candidate))\n"
    )
    tested = sandbox.run(test_code)
    print(tested.model_dump_json())
    # In the real loop, return test output to the LLM and inspect PASS/FAIL.
    # Execution status 'ok' does not itself establish benchmark correctness.

    submitted = sandbox.run(f"final_answer({solution!r})")
    print(submitted.model_dump_json())
    assert submitted.status == "final_answer"
    assert submitted.final_answer == solution
finally:
    sandbox.close()
```

For SWE-bench, once its server is implemented, generated code can use discovered
file/test tools and finally call `final_answer(get_patch())`. The SWE-bench MCP
server is currently unfinished; this is the intended flow, not a runnable example.

## 8. Agent loop and logging

The integration order is:

1. Start Sandbox and construct the full system prompt with its manual.
2. Call the LLM; record usage, latency, endpoint, raw response, and retries.
3. Extract/convert actions into Python. Report extraction problems explicitly.
4. Execute code and log SandboxResult before testing completion.
5. Stop on `status == "final_answer"`; otherwise append the real observation.
6. Finish within task budgets, write SolutionOutput, and clean up in finally.

The core execution fragment is:

```python
result = sandbox.run(extracted_code)
logged_output = result.model_dump_json()
# Record the step even if it submits the final answer.

if result.status == "final_answer":
    solution = result.final_answer
    # Stop the loop; create SolutionOutput.
else:
    observation = format_observation(result)
    # Append to LLM history and continue within budgets.
```

`StepMetrics.sandbox_output` is a string in `agent/models.py`; use
`result.model_dump_json()` so all observation fields remain available. Also record
`llm_output`, `sandbox_input`, `retries`, tokens, request latency, endpoint and
model. Log the complete system prompt in SolutionOutput. Save the LLM response
as received; do not replace it with extracted Python. Subject references:
V.3, p. 19; V.4, pp. 22-24; VI.5, p. 35.

Whole-task budgets belong to the Agent (subject, VI.1, p. 33):

| Benchmark | Iterations | Input tokens | Output tokens | Task time |
| --- | ---: | ---: | ---: | ---: |
| MBPP | 10 | 6,000 | 1,500 | 120 seconds |
| SWE-bench | 30 | 300,000 | 10,000 | 900 seconds |

Token totals accumulate across the task, including thinking tokens where used.
Count every actual LLM request, including retries. Task budgets do not reset
between executions. The per-code Sandbox timeout excludes MCP wait, as required
by V.2, p. 16; MCP time still consumes whole-task wall time. Pre/post-call budget
checks alone cannot interrupt a blocking call; strict task deadlines need
appropriate supervision/cancellation at the Agent orchestration boundary.

## 9. Why these decisions were made

| Decision | Reason and requirement |
| --- | --- |
| Sandbox owns MCPClient | One execution API for the Agent; explicit subject boundary, p. 16 |
| Separate startup from construction | Connection failures can be handled before starting the Agent loop |
| Structured result | Avoid ambiguity between printed text, completion, and errors; result schema is our design |
| Separate stdout, stderr, and error | Printed diagnostics and exceptions are different observations |
| Separate final_answer | Submission must not depend on output formatting; subject pp. 13-14 |
| Fresh child per run | Predictable cleanup and no arbitrary namespace serialization; current design choice |
| Parent timeout supervision | Child code can catch its alarm; the parent must still stop runaway execution |
| Exclude MCP wait from code timeout | Separate execution domains; required by subject p. 16 |
| Parent-readable capture files | Recover partial output after a forced worker stop; feedback required p. 11 |
| Bounded output and truncation flags | Limit capture storage/context; cap is optional, explicit truncation feedback is required when used |
| Keyword-only MCP calls | Matches existing wrappers; manual tells the LLM how to call them |
| Dynamic manual | Connected server schemas are the tool documentation; required p. 15 |
| Direct open blocked | File workflows go through MCP; independent child filesystem restrictions still apply |
| Preserve control exceptions | Correct outer shutdown handling; required p. 14 |

The official subject is the source of truth. These explanations distinguish
subject obligations from implementation choices; reference code is not authority.

## 10. Remaining work and integration limits

- File-open and directory-listing restrictions exist; filesystem mutations and
  further bypass paths still need coverage.
- Network enforcement and additional dynamic introspection/module-capability
  restrictions are unfinished. Do not treat this as a fully secure boundary yet.
- IPC still uses pickle-based Pipe messages; safer serialization and bounded
  child MCP waits are pending.
- Some setup/transport failures can raise or become child_crash; complete
  infrastructure diagnostics, configuration validation and memory tests remain.
- MCP tools are discovered; resource/prompt exposure is not implemented yet.
- MCP error classification and independent request timeout configuration at the
  public Sandbox boundary need improvement. The current client tool timeout is
  30 seconds, potentially too short for long benchmark tools.
- The stdout/stderr cap does not bound MCP return values, error text, submitted
  answers, total history, or all tool-side logs. The Agent must manage its context
  budget and explain any additional observation truncation.
- Output capture currently covers Python stream writes, not all native writes
  directly to stdout/stderr file descriptors.
- Complete CLI support, transport integration tests, and Python 3.10 verification
  remain. Current pyproject requires >=3.12; the subject requires Python 3.10.
- Existing MBPP candidate-test execution needs its own timeout/isolation review;
  the SWE-bench server still needs implementation.

Start Agent integration against this contract now. Coordinate changes to public
fields/lifecycle with the Sandbox teammate; keep internal hardening work behind
the same API where possible.
