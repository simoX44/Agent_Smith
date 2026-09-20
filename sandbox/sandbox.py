from sandbox.config import SandboxConfig
from typing import List
import builtins
import importlib
import sys
import io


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
        BLOCKED = {
            "open", "exec", "eval", "compile",
            "__import__", "input", "memoryview",
            "__loader__", "__spec__"
        }

        safe_builtins = {
            name: func 
            for name, func in vars(builtins).items()
            if name not in BLOCKED
        }

        # then add your safe_import back
        safe_builtins["__import__"] = self._make_safe_import()

        safe_globals = {"__builtins__": safe_builtins}
        
        try:
            stdout_capture = io.StringIO()
            sys.stdout = stdout_capture
            exec(code, safe_globals)
            sys.stdout = sys.__stdout__
            return stdout_capture.getvalue()
        
        except Exception as e:
            sys.stdout = sys.__stdout__
            return f"error: {str(e)}" 
