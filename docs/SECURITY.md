# Security model

Nexora treats Gemini output as untrusted instructions.

- File operations resolve canonical paths and reject traversal outside the
  selected project, including absolute paths and `..` escapes.
- Read operations reject binary data and files larger than 1 MB.
- Search and listings skip dependency, VCS, and virtual-environment directories.
- File writes use a temporary file followed by an atomic replace.
- Exact edits fail when the target fragment is missing or appears more than once.
- Shell commands show the complete command and default to **No**.
- Command execution has a bounded timeout and captured output size.
- API keys never enter SQLite, logs, project files, prompts, or tool results.
- Agent loops stop after 12 model turns and respect user cancellation between calls.

The selected project still contains user-owned code. Review changes and command
requests just as you would in any coding agent.

