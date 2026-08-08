# Nexora architecture

Nexora separates the desktop surface, Gemini transport, agent loop, local tools,
and persistence so each boundary can fail without taking down the application.

```text
PySide6 desktop
    |
    +-- onboarding -------- Gemini model discovery
    +-- workspace --------- projects, conversations, activity, files
    |       |
    |       `-- worker thread
    |              |
    |              +-- GeminiService ---- model calls / image generation
    |              `-- ToolRunner ------- guarded local operations
    |
    +-- SettingsStore ----- OS credential manager + non-secret JSON
    `-- Storage ----------- local SQLite projects and conversations
```

## Boundaries

- `ui/` owns presentation and main-thread state only.
- `services/gemini.py` translates Gemini responses and normalizes provider errors.
- `agent/tools.py` is the local trust boundary. Every path is resolved beneath
  the selected project before an operation starts.
- `services/storage.py` owns SQLite transactions and never stores credentials.
- `config.py` stores the API key in the operating system credential manager. If
  that backend is unavailable, the key remains in memory for the current session.

## Agent loop

The selected model receives project-safe function declarations. Nexora executes
returned calls, appends structured function responses, and stops when the model
returns text, the user cancels, or the 12-step safety limit is reached. The UI
keeps a strong reference to both the worker and its thread until completion.
Follow-up prompts are queued in the workspace and start sequentially against the
same selected project.

Projects, task titles, and visible user/assistant messages are persisted in the
local SQLite database. Selecting a project opens its most recently updated task,
and the same messages are supplied as Gemini context when the user continues it.
Starting a new task clears only the active context; it never deletes prior task
history. In-flight API calls and queued prompts remain session-scoped.
Task titles can be renamed in place. Deleting a task removes its conversation
and messages in one foreign-key-cascaded SQLite transaction; project files and
generated assets are deliberately outside that deletion scope.

Shell commands use a session-scoped approval policy. The default pauses the
worker and asks before every command. A clearly warned Full access option can
auto-approve commands for new tasks in the current app session; it is never
persisted as a silent default.

## Model compatibility

Model discovery filters endpoints that Google has permanently shut down even
when the Models API still returns them. Current stable coding models are sorted
ahead of preview and legacy options. Agent requests avoid deprecated sampling
parameters so the same tool loop works with the latest Gemini generations.

Provider failures are normalized by HTTP category: quota (429), credentials
(401), project access (403), retired or unavailable models (404), incompatible
requests (400), timeout, and network failure. The UI keeps the prompt and shows
a cause plus a concrete recovery path.

## Image behavior

`/image` uses the selected model when it advertises image capability. Otherwise,
Nexora tries another image-capable model exposed by the same API key. If the
account has none, it creates a local SVG placeholder that preserves the prompt.
The conversation succeeds in all three cases and explains which path ran.
