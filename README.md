<p align="center">
  <img src="assets/nexora.svg" alt="Nexora mark" width="112">
</p>

# Nexora

A local-first Gemini desktop workspace that can inspect, edit, test, and create
inside the project folders you choose.

- **Capability-aware models:** verifies your API key, lists the models your
  account can use, and labels Text, Vision, Tools, Image, and Thinking support.
- **Project-scoped agent:** reads, searches, writes, edits, and runs approved
  commands without allowing file tools to escape the selected folder.
- **Resilient image tasks:** uses an available image model or writes a useful
  local placeholder instead of crashing the conversation.
- **Desktop-first workflow:** combines projects, conversation, tool activity,
  and the live file tree in one focused dark interface.
- **Private local state:** keeps conversations in local SQLite and credentials
  in the operating system credential manager.

```text
API key -> available models -> selected capability mode
                                     |
project folder -> task -> Gemini -> tool approval -> local changes
                       |                 |
                       `---- activity ---'
```

<p align="center">
  <a href="#getting-started"><strong><u>Run Nexora</u></strong></a>
  ·
  <a href="#model-modes"><strong><u>Model modes</u></strong></a>
  ·
  <a href="#local-tools"><strong><u>Local tools</u></strong></a>
  ·
  <a href="#build-the-windows-app"><strong><u>Build the EXE</u></strong></a>
</p>

## Getting Started

Requirements:

- Windows 10 or 11
- Python 3.11 or newer
- A Gemini API key from [Google AI Studio](https://aistudio.google.com/app/apikey)

From the checked-out project folder:

```powershell
cd "My Own Claude Code - Upgrade"
.\scripts\setup.ps1
.\scripts\run.ps1
```

Paste your Gemini API key, choose one of the returned models, select **Open
Nexora**, then add a project folder from the left navigation rail.

The setup script creates `.venv`, installs Nexora and its developer tools, and
does not write the API key to the repository.

## Use the Workspace

Try a coding task:

```text
Inspect this project, explain the architecture, and add focused tests for the
most fragile module. Run the relevant test command when you are done.
```

Create an image in the current project:

```text
/image A restrained dark desktop app icon, green star mark, transparent background
```

Press `Enter` to send, `Shift+Enter` for a new line, and **Stop** to cancel
future agent steps. Nexora shows the complete shell command before it can run.

## Model Modes

Nexora queries the Gemini Models endpoint after authentication instead of
shipping a stale hard-coded list.

| Mode | What Nexora enables |
| --- | --- |
| Write code | Text, project tools, and multimodal understanding |
| Code + image | Coding tools plus native image generation |
| Image generation | `/image` tasks without project tool execution |
| Text only | Conversation without local code tools |

Capabilities are derived from API metadata first. Model names and descriptions
provide a conservative fallback when the API does not expose a dedicated flag.
Availability and free-tier limits are controlled by Google and may vary by
account, region, and date.

## Local Tools

| Tool | Behavior |
| --- | --- |
| `list_files` | Lists up to 500 project entries and skips dependency caches |
| `read_file` | Reads UTF-8 text up to 1 MB |
| `search_text` | Searches text recursively with bounded output |
| `write_file` | Atomically creates or replaces a project file |
| `edit_file` | Replaces one exact text fragment or fails safely |
| `run_command` | Runs in the project only after an explicit approval dialog |

All file paths pass through a canonical project-boundary check. Nexora rejects
absolute or relative traversal outside the selected project.

## Build the Windows App

Create the distributable desktop application:

```powershell
.\scripts\build.ps1
```

The executable is written to:

```text
dist/Nexora/Nexora.exe
```

The folder contains the Python runtime and required libraries, so recipients do
not need a separate Python installation. Distribute the complete `dist/Nexora`
folder, not only the executable.

## Commands

| Command | What it does |
| --- | --- |
| `.\scripts\setup.ps1` | Create the virtual environment and install dependencies |
| `.\scripts\run.ps1` | Launch the desktop app |
| `.\scripts\test.ps1` | Run Ruff and the offline test suite |
| `.\scripts\build.ps1` | Package the Windows application with PyInstaller |

## Privacy and Safety

- Gemini receives prompts, conversation context, and tool results required for
  the current task.
- Project files are sent only when the model requests `read_file` or a search
  result includes their matching lines.
- The API key is stored with the OS credential backend when available. If that
  backend fails, Nexora keeps the key only for the current process.
- Local projects, API keys, generated images, databases, and build outputs are
  ignored by Git.
- The free Gemini tier can use submitted content to improve Google products;
  review Google's current terms before using sensitive code.

Read [the security model](docs/SECURITY.md) for the trust boundaries and
[the UX state map](docs/UX_STATES.md) for failure and recovery behavior.

## Architecture

```text
src/nexora/
|-- agent/
|   `-- tools.py          # workspace guard and local tool execution
|-- services/
|   |-- gemini.py         # model discovery, agent loop, image generation
|   `-- storage.py        # SQLite project and conversation state
|-- ui/
|   |-- main_window.py    # workspace and background task coordination
|   |-- onboarding.py     # API key validation and model selection
|   |-- theme.py          # dark product UI tokens
|   `-- widgets.py        # composer, messages, and activity rows
|-- app.py                # desktop entry point
|-- config.py             # settings and credential storage
`-- models.py             # typed model capabilities and app records
```

The detailed flow lives in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Development

Tests use temporary folders and mocked model metadata; they never call the live
Gemini API.

```powershell
.\scripts\test.ps1
```

When changing agent behavior, preserve the project boundary, command approval,
bounded outputs, cancellation checks, and the 12-turn loop limit.

## License

[MIT](LICENSE)
