from sandbox.config import SandboxConfig
from typing import List, Any
import builtins
import importlib
import sys
import io
import resource
import signal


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
    def __init__(self, config: SandboxConfig) -> None:
        self.config = config


    def _make_safe_import(self):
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

    def execute(self, code: str) -> str:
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
        safe_globals = {"__builtins__": safe_builtins}
        safe_globals["final_answer"] = final_answer # type: ignore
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
            return f"error: {str(e)}"

        finally:
            # reset stdout to its original state in case of an error
            sys.stdout = sys.__stdout__
            # disable the alarm if the code finish executing before the timeout
            signal.alarm(0)
