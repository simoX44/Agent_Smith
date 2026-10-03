from pydantic import BaseModel, Field
from typing import List, Literal 


class SandboxConfig(BaseModel):
    """Sandbox configuration for student solutions.
    Uses allowlist approach: only imports in authorized_imports are allowed.
    Everything else is blocked by default.
    """
    authorized_imports: List[str] = Field(
        default_factory=lambda: [
            "math", "math.*", "collections",
            "collections.*","itertools", "re",
            "json","typing", "typing.*", "functools",
            "operator", "heapq", "bisect", "copy", "string",
            "random", "datetime", "datetime.*", "array", "cmath",
    ])

    allowed_directories: List[str] = Field(
        default_factory=lambda: ["/testbed", "/tmp/agent"]
    )
    max_execution_time_seconds: int = 30
    max_memory_mb: int = 512


class SandboxError(BaseModel):
    kind: Literal[
        "syntax", "runtime", "security", "mcp", "infrastructure"
    ]
    type: str
    message: str
    tool_name: str | None = None


class SandboxResult(BaseModel):
    status: Literal[
        "ok",
        "final_answer",
        "error",
        "timeout",
        "memory_limit",
        "child_crash",
    ]

    stdout: str = ""
    stderr: str = ""
    final_answer: str | None = None
    error: SandboxError | None = None
    output_partial: bool = False

    truncated_streams: list[str] = Field(default_factory=list)
