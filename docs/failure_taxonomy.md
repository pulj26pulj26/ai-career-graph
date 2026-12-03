# A2 Node: Failure Taxonomy & Remediation Matrix

| Failure Type | Root Cause | Recoverability | Expected Action | Actual Action (Derived) |
| :--- | :--- | :--- | :--- | :--- |
| `ToolExecutionError` | External API/Database down | Fatal | Safe Mode (Fallback) | Safe Mode logged, Cache used |
| `SemanticLossError` | Token budget strict truncation | Fatal | Abort & Prompt refinement | Aborted execution, saved tokens |
| `LLMError` (RateLimit) | Provider quota exceeded | Recoverable | Retry with exponential backoff | Retried N times, then fallback |
| `LLMError` (Server) | Provider internal error | Recoverable | Immediate fallback switch | Switched to fallback model |
