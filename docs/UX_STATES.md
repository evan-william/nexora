# Product behavior and reachable states

## Internal product brief

- **User:** a developer who knows the folder they want to work in but may not
  know which Gemini models their API key exposes.
- **Job:** inspect and change a local project through a focused desktop agent.
- **Current behavior:** a terminal-only loop crashes on missing keys, API errors,
  unsafe paths, malformed tool calls, or unsupported model capabilities.
- **Desired outcome:** connect once, choose an understandable model, add projects,
  run coding tasks, inspect tool activity, and recover from failures without
  losing the prompt.
- **Success signal:** a first task completes or stops safely, with local changes
  and tool outcomes visible.
- **Non-goals:** cloud project sync, autonomous background execution, hidden shell
  access, or billing management.
- **Object / action / consequence:** a task operates on one selected project;
  writes stay within it; shell execution requires approval; cancel stops future
  agent steps.
- **Permissions:** the desktop user chooses the project and approves commands.

## State coverage

| Surface | Reachable states and recovery |
| --- | --- |
| Connection | Empty key, validating, connected, invalid key, offline, quota, no usable models |
| Model list | Loading, empty, populated, long descriptions, capability mismatch |
| Projects | Never added, one project, many projects, invalid/missing folder |
| Conversation | Empty guidance, populated, running, tool activity, cancelled, API error, safety limit |
| Composer | Empty validation, ready, disabled while running, preserved prompt in transcript |
| Files | No project, populated, refresh after writes, unreadable/binary file |
| Image | Selected model, alternate image model, no image model placeholder, provider failure |
| Command | Waiting for approval, approved, declined, timeout, non-zero exit |

The UI follows `rule/cover-reachable-states`, `rule/empty-state-action`,
`rule/error-states-recovery`, `rule/preserve-user-input`,
`rule/keyboard-complete-flow`, and `rule/name-object-scope-consequence`.

