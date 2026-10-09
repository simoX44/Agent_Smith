class LLMError(Exception):
    """Base class for LLM-related errors."""
    def __init__(self, message: str):
        super().__init__(f"LLMError: {message}")