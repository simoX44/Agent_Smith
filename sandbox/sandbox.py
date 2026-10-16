from sandbox.config import SandboxConfig
from typing import Any, Callable
import builtins
import io
from types import ModuleType
import tempfile
import time
import resource
import signal
from pathlib import Path
import ast
import os
import sys
from multiprocessing.connection import Connection, wait
from multiprocessing import Process, Pipe
import json
from sandbox.mcp_client import MCPClient

from sandbox.config import SandboxConfig, SandboxResult, SandboxError
from contextlib import redirect_stdout, redirect_stderr


class BoundedTextCapture(io.TextIOBase):
    def __init__(self, file, limit: int):
        self._file = file
        self._capacity = limit + 1
        self._written = 0

    def writable(self) -> bool:
        return True

    def write(self, text: str) -> int:
        remaining = self._capacity - self._written

        if remaining > 0:
            data = text[:remaining].encode(
                "utf-8", errors="backslashreplace"
            )[:remaining]

            written = self._file.write(data)
            self._written += written

        return len(text)

    def flush(self) -> None:
        self._file.flush()

    def close(self) -> None:
        if not self.closed:
            try:
                super().close()
            finally:
                self._file.close()


class MCPToolError(RuntimeError):
    """An MCP tool call failed."""


class Sandbox:
    def __init__(
        self,
        config: SandboxConfig,
        mcp_stdio: str | None = None,
        mcp_server: str | None = None,
        max_output_bytes: int = 2000
    ) -> None:
        if mcp_stdio and mcp_server:
            raise ValueError(
                "Use either mcp_stdio or mcp_server, not both."
            )

        if max_output_bytes <= 0:
            raise ValueError("max_output_bytes must be Positive. and > 0")
        self.max_output_bytes = max_output_bytes

        self.config = config
        self.mcp_stdio = mcp_stdio
        self.mcp_server = mcp_server

        self.mcp_client: MCPClient | None = None
        self.tools: list[dict[str, Any]] | None = None
        self.connection: Connection | None = None
        self.started = False

    def start(self) -> None:
        if self.started:
            return

        target = self.mcp_stdio or self.mcp_server

        if target is None:
            self.started = True
            return

        self.mcp_client = MCPClient(target)

        try:
            self.mcp_client.start()
            self.tools = self.mcp_client.list_tools()
            for tool in self.tools:
                if tool["name"] in {"final_answer", "__builtins__",
                    "list_resources",
                    "read_resource",
                    "list_prompts",
                    "get_prompt",
                }:
                    raise ValueError(
                        f"MCP tool name '{tool['name']}' is reserved by Sandbox."
                    )

        except Exception:
            try:
                self.mcp_client.stop()
            except Exception:
                pass

            self.mcp_client = None
            self.tools = None
            raise

        self.started = True

    def close(self) -> None:

        try:
            if self.mcp_client is not None:
                self.mcp_client.stop()

        finally:
            self.mcp_client = None
            self.tools = None
            self.started = False
   

    def _child_entry(
        self,
        code: str,
        connection: Connection,
        unused_connection: Connection,
        stdout_file,
        stderr_file
    ) -> None:
        # The child must not retain the parent's endpoint.
        unused_connection.close()
        
        self.connection = connection
        
        self._stdout_capture = BoundedTextCapture(
            stdout_file,
            self.max_output_bytes,
        )
        self._stderr_capture = BoundedTextCapture(
            stderr_file,
            self.max_output_bytes,
        )

        try:
            try:
                result = self._execute(code)

            except KeyboardInterrupt:
                connection.send({
                    "type": "control",
                    "exception": "KeyboardInterrupt",
                })

            except SystemExit as e:
                exit_code = e.code

                # Keep the control message limited to simple values.
                if exit_code is not None and not isinstance(exit_code, (int, str)):
                    exit_code = "Sandbox requested exit."

                connection.send({
                    "type": "control",
                    "exception": "SystemExit",
                    "code": exit_code,
                })

            else:
                connection.send({
                    "type": "result",
                    "result": result,
                })

        finally:
            connection.close()
            self.connection = None
            self._stdout_capture.close()
            self._stderr_capture.close()


    def run(self, code: str) -> SandboxResult:
        if not self.started:
            raise RuntimeError("Sandbox is not started.")
        
        stdout_file = tempfile.TemporaryFile(mode="w+b", buffering=0)
        stderr_file = tempfile.TemporaryFile(mode="w+b", buffering=0)
        result: SandboxResult | None = None
        
        parent_conn, child_conn = Pipe()
        process = Process(
            target=self._child_entry,
            args=(
                code,
                child_conn,
                parent_conn,
                stdout_file,
                stderr_file,
            )
        )
        process_started = False

        try:
            process.start()
            process_started = True

            # The parent must not retain the child's endpoint.
            child_conn.close()

            deadline = (
                time.monotonic()
                + self.config.max_execution_time_seconds
            )

            while True:
                remaining = deadline - time.monotonic()

                if remaining <= 0:

                    result = SandboxResult(
                        status="timeout",
                        output_partial=True,
                        error=SandboxError(
                            kind="runtime",
                            type="TimeoutError",
                            message="Execution time exceeded the limit.",
                        ),
                    )
                    return result

                ready = wait(
                    [parent_conn, process.sentinel],
                    timeout=remaining,
                )

                if not ready:
                    continue 

                # Read pending messages before handling process exit.
                if parent_conn in ready:
                    try:
                        message = parent_conn.recv()
                    except EOFError:
                        break

                    if message["type"] == "mcp_call":
                        mcp_started = time.monotonic()
                        
                        try:
                            if self.mcp_client is None:
                                raise RuntimeError(
                                    "MCP client is not initialized."
                                )

                            operation = message.get("operation", "call_tool")
                            arguments = message["arguments"]

                            if operation == "call_tool":
                                response = self.mcp_client.call_tool(
                                    message["tool_name"],
                                    arguments,
                                )
                            elif operation == "list_resources":
                                response = self.mcp_client.list_resources()
                            elif operation == "read_resource":
                                response = self.mcp_client.read_resource(
                                    uri=arguments["uri"],
                                )
                            elif operation == "list_prompts":
                                response = self.mcp_client.list_prompts()
                            elif operation == "get_prompt":
                                response = self.mcp_client.get_prompt(
                                    name=arguments["name"],
                                    arguments=arguments.get("arguments"),
                                )
                            else:
                                raise ValueError(f"Unknown MCP operation: {operation}") 

                        except Exception as e:
                            reply = {
                                "type": "mcp_error",
                                "error": str(e),
                                "error_type": type(e).__name__,
                            } 

                        else:
                            reply = {
                                "type": "mcp_response",
                                "result": response,
                            }
                        finally:
                            deadline += time.monotonic() - mcp_started
                        
                        try:
                            parent_conn.send(reply)
                        except (BrokenPipeError, EOFError, OSError):
                            break


                    elif message["type"] == "control":
                        if message["exception"] == "KeyboardInterrupt":
                            raise KeyboardInterrupt

                        if message["exception"] == "SystemExit":
                            raise SystemExit(message.get("code"))

                        raise RuntimeError("Unknown child control exception.")


                    elif message["type"] == "result":
                        result = message["result"]

                        if not isinstance(result, SandboxResult):
                            raise RuntimeError(
                                "Child returned an invalid execution result."
                            )

                        return result

                    else:
                        raise RuntimeError(
                            "Child sent an unknown message type."
                        )

                elif process.sentinel in ready:
                    break

            result = SandboxResult(
                status="child_crash",
                output_partial=True,
                error=SandboxError(
                    kind="infrastructure",
                    type="ChildProcessError",
                    message="Child exited without returning a result.",
                ),
            )
            return result

        finally:
            try:
                parent_conn.close()
                child_conn.close()

                if process_started:
                    process.join(timeout=1)

                    if process.is_alive():
                        process.terminate()
                        process.join(timeout=1)

                    if process.is_alive():
                        process.kill()
                        process.join(timeout=1)

                    if process.is_alive():
                        raise RuntimeError(
                            "Sandbox child could not be stopped."
                        )

                process.close()

                if result is not None:
                    limit = self.max_output_bytes

                    stdout_file.seek(0)
                    stderr_file.seek(0)

                    stdout_data = stdout_file.read(limit + 1)
                    stderr_data = stderr_file.read(limit + 1)

                    result.truncated_streams = []

                    if len(stdout_data) > limit:
                        result.truncated_streams.append("stdout")

                    if len(stderr_data) > limit:
                        result.truncated_streams.append("stderr")

                    result.stdout = stdout_data[:limit].decode(
                        "utf-8", errors="replace"
                    )
                    result.stderr = stderr_data[:limit].decode(
                        "utf-8", errors="replace"
                    )
              

            finally:
                stdout_file.close()
                stderr_file.close()
        

    def _make_callable(
        self,
        tool_name: str,
        operation: str = "call_tool",
    ) -> Callable:
        """ Make a callable function for the given
            tool name that calls the MCP client."""
        def wrapper(**kwargs: Any):
            if self.connection is None:
                raise ValueError("Sandbox connection is not initialized.")
            
            remaining_time = signal.alarm(0)
            try:
                self.connection.send({
                    "type": "mcp_call",
                    "operation": operation,
                    "tool_name": tool_name,
                    "arguments": kwargs,
                })

                response = self.connection.recv()

                if response.get("type") == "mcp_error":
                    error = MCPToolError(response["error"])
                    error.tool_name = tool_name
                    error.original_type = response.get(
                        "error_type", "MCPToolError"
                    )
                    raise error 

                if response.get("type") == "mcp_response":
                    return response["result"]

                raise RuntimeError("Invalid response from sandbox parent.") 

            finally:
                if remaining_time > 0:
                    signal.alarm(remaining_time)

        return wrapper

    def _get_tools(self) -> dict[str, object]:
        """ Get a dictionary of tool names to callable functions
            that call the MCP client.""" 

        if self.tools == None:
            raise ValueError("Tools are not available.")

        tools: dict[str, object] = {}
        for tool in self.tools:
            tools[tool["name"]] = self._make_callable(tool["name"])
        for operation in ( "list_resources",  "read_resource", "list_prompts",
                            "get_prompt",):
        
            tools[operation] = self._make_callable(
                tool_name=operation,
                operation=operation,
            )
        return tools

    def _make_safe_import(self):
        allowed_imports = self.config.authorized_imports

        def is_allowed(name: str) -> bool:
            return name in allowed_imports or any(
                name == pattern[:-2]
                or name.startswith(pattern[:-2] + ".")
                for pattern in allowed_imports
                if pattern.endswith(".*")
            )

        def safe_import(
            name,
            globals=None,
            locals=None,
            fromlist=(),
            level=0,
        ):
            if level != 0:
                raise ImportError(
                    "Relative imports are not supported in the sandbox."
                )

            if not is_allowed(name):
                raise ImportError(
                    f"Import of '{name}' is not allowed in the sandbox."
                )

            module = builtins.__import__(
                name, globals, locals, fromlist, level
            )

            # Check module objects exposed by a from-import.
            names = fromlist or ()

            if "*" in names:
                names = getattr(
                    module,
                    "__all__",
                    [key for key in vars(module) if not key.startswith("_")],
                )

            for item in names:
                value = getattr(module, item, None)

                if isinstance(value, ModuleType):
                    if not is_allowed(value.__name__):
                        raise ImportError(
                            f"Import of '{value.__name__}' "
                            "is not allowed in the sandbox."
                        )

            return module

        return safe_import



    def _validate_code(self, code: str) -> None:
        tree = ast.parse(code)

        blocked_attributes = {
            "gi_frame", "cr_frame", "ag_frame",
            "f_globals", "f_locals", "f_builtins", "f_back",
            "tb_frame", "tb_next",
        }

        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute):
                if (
                    node.attr.startswith("_")
                    or node.attr in blocked_attributes
                ):
                    raise PermissionError(
                        f"Access to attribute '{node.attr}' is blocked."
                    )

            if isinstance(node, ast.Name):
                if node.id.startswith("__"):
                    raise PermissionError(
                        f"Access to name '{node.id}' is blocked."
                    )

    def _install_filesystem_guard(self) -> None:
        def audit(event, args):

            if event not in {
                "open",
                "os.listdir",
                "os.scandir",
                "os.remove",
                "os.rmdir",
            }:
                return

            if event in {"os.remove", "os.rmdir"}:
                if args[1] not in (None, -1):
                    raise PermissionError(
                        "Deletion using a directory descriptor is blocked."
                    ) 

            path = args[0]

            # Listing without a path means the current directory.
            if path is None:
                path = os.getcwd()

            if isinstance(path, int):
                raise PermissionError(
                    "Opening existing file descriptors is blocked."
                )

            if not self._is_allowed_path(os.fsdecode(path)):
                raise PermissionError(
                    "File access outside allowed_directories is blocked."
                )

        sys.addaudithook(audit)

    def _install_network_guard(self):
        def audit(event, args):
            if event.startswith("socket."):
                raise PermissionError(
                    "Network access is blocked in the sandbox."
                )
        return sys.addaudithook(audit)

    def _is_allowed_path(self, path: str) -> bool:
        resolved = Path(path).resolve()

        return any(
            resolved.is_relative_to(Path(directory).resolve())
            for directory in self.config.allowed_directories
        )

    def _execute(self, code: str) -> SandboxResult:
        """
        Execute the given code in a sandboxed environment.
        Returns a dictionary with the execution result or error.
        """

        def signal_handler(signum, frame):
            """ Handle the timeout signal by raising a TimeoutError.
            args:
                the args not used in this function because we
                only need to raise the TimeoutError when the signal is received.
                    signum: The signal number.
                    frame: The current stack frame (not used).
            """
            raise TimeoutError("Execution time exceeded the limit.")

        BLOCKED = {
            "open", "exec", "eval", "compile",
            "__import__", "input", "memoryview",
            "__loader__", "__spec__",
            "getattr", "setattr", "delattr",
            "vars", "globals", "locals", "dir",
            "help", "breakpoint", "exit", "quit",
        }       
        # create a safe builtins dictionary by filtering out blocked functions
        safe_builtins = {
            name: func 
            for name, func in vars(builtins).items()
            if name not in BLOCKED
        }
        # then add your safe_import back
        safe_builtins["__import__"] = self._make_safe_import()
        
        completion_signal = type(
            "_FinalAnswerException",
            (BaseException,),
            {},
        )

        safe_globals: dict[str, Any] = {
            "__builtins__": safe_builtins,
        }

        answer_state = {
            "submitted": False,
            "answer": None,
        }

        answer_globals = {
            "__builtins__": safe_builtins,
            "_FinalAnswerException": completion_signal,
            "_answer_state": answer_state,
        }

        exec(
            "def final_answer(solution):\n"
            "    if not isinstance(solution, str):\n"
            "        raise TypeError('final_answer() requires a string.')\n"
            "    if not _answer_state['submitted']:\n"
            "        _answer_state['answer'] = solution\n"
            "        _answer_state['submitted'] = True\n"
            "    raise _FinalAnswerException(solution)\n",
            answer_globals,
        )

        safe_globals["final_answer"] = answer_globals["final_answer"]        

        if self.tools is not None:
            safe_globals.update(self._get_tools()) 
        # Convert MB to bytes
        limit = self.config.max_memory_mb * 1024 * 1024
        #raise a MemoryError if the limit is exceeded
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    
        # set the signal handler for the alarm signal 
        # 'arg 1 is the signal number'
        # 'arg 2 is the function to call when the signal is received'
        signal.signal(signal.SIGALRM, signal_handler)
        
        # set an alarm for the maximum execution time
        signal.alarm(self.config.max_execution_time_seconds)
        
        stdout_capture = self._stdout_capture
        stderr_capture = self._stderr_capture

        result = SandboxResult(status="ok")

        try:
            with redirect_stdout(stdout_capture), redirect_stderr(stderr_capture):
                self._install_filesystem_guard()
                self._install_network_guard()
                self._validate_code(code) 
                exec(code, safe_globals)

        except completion_signal as e:
            result.status = "final_answer"
            result.final_answer = e.args[0]
        
        except TimeoutError as e:
            result.status = "timeout"
            result.output_partial = True
            result.error = SandboxError(
                kind="runtime",
                type=type(e).__name__,
                message=str(e),
            )

        except MemoryError:
            result.status = "memory_limit"
            result.output_partial = True
            result.error = SandboxError(
                kind="runtime",
                type="MemoryError",
                message="Memory limit exceeded.",
            )

        except Exception as e:
            result.status = "error"
            result.error = SandboxError(
                kind=(
                    "mcp" if isinstance(e, MCPToolError)
                    else "syntax" if isinstance(e, SyntaxError)
                    else "security" if isinstance(e, PermissionError)
                    else "runtime"
                ),
                type=getattr(e, "original_type", type(e).__name__),
                message=str(e),
                tool_name=getattr(e, "tool_name", None),
            ) 

        finally:
            signal.alarm(0)
            stdout_capture.flush()
            stderr_capture.flush()


        if (answer_state["submitted"] and
            result.status not in ("timeout", "memory_limit")):

            result.status = "final_answer"
            result.final_answer = answer_state["answer"]
        
        return result
        

    def get_manual(self) -> str:
        if not self.started:
            raise RuntimeError("Sandbox is not started.")

        sections = [
            "Sandbox manual",
            "",
            "Write Python code to execute in the sandbox.",
            "Each execution starts with a fresh namespace.",
            "Variables and functions do not persist between executions.",
            "Use print() to make returned values visible in observations.",
            "",
            f"Allowed imports: {', '.join(self.config.authorized_imports)}",
            f"Allowed filesystem directories: {self.config.allowed_directories}",
            "Builtin open() is unavailable. Use MCP tools for task files.",
            f"Execution time limit: {self.config.max_execution_time_seconds} seconds.",
            "Time waiting for MCP tools is excluded from that execution limit.",
            f"Memory limit: {self.config.max_memory_mb} MB.",
            f"Captured output limit: {self.max_output_bytes} bytes per stream.",
            "When output is truncated, only its beginning is shown.",
            "",
            "Submission:",
            "Call final_answer(solution_string) to submit your answer.",
            "For MBPP, submit the solution's Python source code.",
            "For SWE-bench, submit the git patch.",
            "final_answer is provided by Sandbox, not by the MCP server.",
            "",
            "Available MCP tools:",
        ]

        if not self.tools:
            sections.append("No MCP tools are available.")

        for tool in self.tools or []:
            schema = tool.get(
                "inputSchema",
                tool.get("input_schema", {}),
            )

            sections.extend([
                "",
                f"Tool: {tool['name']}",
                "Call this function using keyword arguments.",
                f"Description: {tool.get('description') or 'Not provided.'}",
                "Argument schema:",
                json.dumps(schema, indent=2, ensure_ascii=False),
            ])

        if self.mcp_client is not None:
            sections.extend([
                "",
                "MCP resources and prompts:",
                "Use these helpers when you need additional data or guidance.",
                "list_resources(): returns available resource descriptions and URIs.",
                "read_resource(uri='...'): returns resource content blocks.",
                "list_prompts(): returns prompt descriptions and argument definitions.",
                "get_prompt(name='...', arguments={...}): returns rendered prompt messages.",
                "Call helpers using keyword arguments.",
                "Use print() to make their results visible in observations.",
            ])

        return "\n".join(sections) 







