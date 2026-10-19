from pydantic import BaseModel, Field
from typing import List, Literal 


class SandboxConfig(BaseModel):
    """Configure allowed imports, filesystem paths, and execution limits."""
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
    """Describe an execution failure and its optional MCP operation."""
    kind: Literal[
        "syntax", "runtime", "security", "mcp", "infrastructure"
    ]
    type: str
    message: str
    tool_name: str | None = None


class SandboxResult(BaseModel):
    """Hold execution status, captured streams, errors, and a final answer."""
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
