from sandbox.config import SandboxConfig
from typing import Any, Callable
import builtins
import importlib
import sys
import io

import resource
import signal

from multiprocessing.connection import Connection
from multiprocessing import Process, Pipe

from sandbox.mcp_client import MCPClient


class FinalAnswerException(Exception):
    """Custom exception to signal that the final answer has been reached.
    because the exec function does not return a value,
    we need to raise an exception to signal that the final answer
    has been reached."""
    
    def __init__(self, solution : Any) -> None:
        self.solution = solution

def final_answer(solution: Any) -> None:
    """ Function to signal that the final answer has been reached."""
    raise FinalAnswerException(solution)


class Sandbox:
    def __init__(
        self,
        config: SandboxConfig,
        mcp_stdio: str | None = None,
        mcp_server: str | None = None,
    ) -> None:
        if mcp_stdio and mcp_server:
            raise ValueError(
                "Use either mcp_stdio or mcp_server, not both."
            )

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

        if target is not None:
            self.mcp_client = MCPClient(target)
            self.mcp_client.start()

            # Discover tools from connected MCP server
            self.tools = self.mcp_client.list_tools()

        self.started = True

    def close(self) -> None:

        if self.mcp_client is not None:
            self.mcp_client.stop()
            self.mcp_client = None

        self.tools = None
        self.started = False
    
    def _child_entry(self, code: str, connection: Connection) -> None:
        
        #print(f"CHILD PID: {os.getpid()}")
        self.connection = connection
        result = self._execute(code)

        connection.send(
            {
                "type": "result",
                "result": result
            }
        )
        connection.close() 

    def run(self, code: str) -> str:
        
        if not self.started:
            raise RuntimeError("Sandbox is not started.") 
            
        # create a pipe for inter-process communication
        parent_conn, child_conn = Pipe()
        # run the sandbox in a separate process
        process = Process(target=self._child_entry, args=(code, child_conn))
        #print(f"MAIN PID: {os.getpid()}")
        process.start()
        # wait for the result from the sandbox process

        while True:
            message = parent_conn.recv()

            if message["type"] == "mcp_call":

                if self.mcp_client is None:
                    parent_conn.send({
                        "type": "mcp_error",
                        "error": "MCP client is not initialized.",
                    })
                    continue 

                try:
                    response = self.mcp_client.call_tool(
                        message["tool_name"],
                        message["arguments"]
                    )

                    parent_conn.send({
                        "type": "mcp_response",
                        "result": response,
                    })

                except Exception as e:
                    parent_conn.send({
                        "type": "mcp_error",
                        "error": str(e),
                    }) 

            elif message["type"] == "result":
                result = message["result"]
                break

        process.join() 
        
        if result is None:
            result = f"No result returned from sandbox execution."

        return result

    def _make_callable(self, tool_name: str) -> Callable:
        """ Make a callable function for the given
            tool name that calls the MCP client."""
        def wrapper(**kwargs: Any):
            if self.connection is None:
                raise ValueError("Sandbox connection is not initialized.")
            
            remaining_time = signal.alarm(0)
            try:
                self.connection.send({
                    "type": "mcp_call",
                    "tool_name": tool_name,
                    "arguments": kwargs,
                })

                response = self.connection.recv()

                if response.get("type") == "mcp_error":
                    raise RuntimeError(response["error"])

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
        
        return tools

    def _make_safe_import(self):
        """ Create a safe import function that only allows imports"""
        allowed_imports = self.config.authorized_imports

        def safe_import(name, *args, **kwargs):
            if name in allowed_imports or any(
                name.startswith(prefix[:-2])
                for prefix in allowed_imports if prefix.endswith(".*")):

                return importlib.import_module(name)
            else:
                raise ImportError(
                    f"Import of '{name}' is not allowed in the sandbox.")
        
        return safe_import

    def _execute(self, code: str) -> str:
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
            "__loader__", "__spec__"
        }
       
        # create a safe builtins dictionary by filtering out blocked functions
        safe_builtins = {
            name: func 
            for name, func in vars(builtins).items()
            if name not in BLOCKED
        }
        # then add your safe_import back
        safe_builtins["__import__"] = self._make_safe_import()
        safe_globals: dict[str, Any] = {"__builtins__": safe_builtins}
        safe_globals["final_answer"] = final_answer # type: ignore
        
        if self.tools is not None:
            safe_globals.update(self._get_tools()) 
        # Convert MB to bytes
        limit = self.config.max_memory_mb * 1024 * 1024

        # set the maximum memory limit for the process 
        #raise a MemoryError if the limit is exceeded
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
    
        # set the signal handler for the alarm signal 
        # 'arg 1 is the signal number'
        # 'arg 2 is the function to call when the signal is received'
        signal.signal(signal.SIGALRM, signal_handler)
        
        # set an alarm for the maximum execution time
        signal.alarm(self.config.max_execution_time_seconds)
        
        try:
            # create a StringIO object to capture stdout
            stdout_capture = io.StringIO()

            # redirect stdout to the StringIO object 
            # (all print statements will go to this object)
            sys.stdout = stdout_capture
            
            # execute the code in the safe environment 
            exec(code, safe_globals)

            # return the captured output as a string
            return stdout_capture.getvalue()

        except FinalAnswerException as e:
            return f"final_answer: {e.solution}"
        
        except Exception as e:
            return f"error: {type(e).__name__}: {str(e)}"

        finally:
            # reset stdout to its original state in case of an error
            sys.stdout = sys.__stdout__
            # disable the alarm if the code finish executing before the timeout
            signal.alarm(0)
