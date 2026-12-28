"""Custom exception hierarchy for FinTrace-Bench."""


class FinTraceError(Exception):
    """Base error for FinTrace-Bench."""


class DatasetError(FinTraceError):
    """Dataset ingestion or validation failure."""


class IsolationViolationError(FinTraceError):
    """Raised when an agent or MCP tool attempts unauthorized access."""


class RetrievalError(FinTraceError):
    """Retrieval or vector indexing error."""


class LLMUnavailableError(FinTraceError):
    """Local Ollama or configured LLM provider unavailable."""


class ToolExecutionError(FinTraceError):
    """Error during MCP or financial tool execution."""


class ExperimentCancelledError(FinTraceError):
    """Experiment was cancelled by user request."""
