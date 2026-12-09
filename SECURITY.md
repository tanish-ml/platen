# Security Policy

## MCP Execution Sandbox (`SandboxPolicy`)

The `openstudio.mcp_server` exposes `execute_script` for LLM agents. All code submitted through MCP is validated and executed by `openstudio.sandbox.SafeScriptExecutor` under `SandboxPolicy`:

1. **Pre-Execution AST Validation:** Parses submitted Python code with `ast.parse()` before compilation and blocks dangerous imports (`subprocess`, `os`, `sys`, `shutil`, `socket`, `ctypes`, `importlib`, `urllib`, `http`, `requests`, `multiprocessing`, etc.), unsafe builtins (`eval`, `exec`, `compile`, `__import__`, `breakpoint`), shell methods (`.system()`, `.popen()`), and reflection escapes (`__subclasses__`, `__globals__`, `__builtins__`), raising `SandboxSecurityError` (`OS-E601`).
2. **Filesystem Path Jail:** Replaces `open()` with a path-jailed wrapper restricting reads and writes strictly to `workspace/` and `agent_kit/`. Path traversal (`../`) and absolute paths outside allowed roots raise `OS-E601`.
3. **Wall-Clock Timeout & Session Bounds:** Enforces a configurable wall-clock timeout (`timeout_seconds=15.0` by default) and bounded LRU session eviction (`max_sessions=16`) in `SessionManager`.

> **Defense-in-Depth Note:** Python in-process sandboxes provide strong guardrails against accidental or naive prompt-injection misuse, but should be paired with OS-level containerization (Docker/gVisor) when executing untrusted multi-tenant code in production.

## Reporting a Vulnerability

Please report security vulnerabilities privately via GitHub Security Advisories on the `openstudio-ai/openstudio` repository rather than opening a public issue. Include reproduction steps, affected version, and suggested remediation if available.
