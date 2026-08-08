# Nexora contributor guide

## Working commands

```powershell
.\scripts\setup.ps1
.\scripts\run.ps1
.\scripts\test.ps1
.\scripts\build.ps1
```

## Project rules

- Keep all filesystem tools contained inside the selected project root.
- Never log or persist a Gemini API key in plaintext.
- Model capabilities come from API metadata first and name-based inference second.
- Every network action needs loading, success, empty, timeout, offline, and error states.
- Destructive or shell actions require explicit user approval.
- UI work must preserve keyboard navigation and visible focus.
- Tests must not call the live Gemini API.

See `docs/ARCHITECTURE.md` and `docs/UX_STATES.md` before changing agent or UI behavior.

