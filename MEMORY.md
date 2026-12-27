# MEMORY.md

## 2026-12-27
- Inspected workspace `C:\Users\MR.PC\Desktop\hora` via `glob`: initially empty (`No files found`).
- Researched 2026 Python developer pain points via `websearch`: malformed/unvalidated inputs (CSV, JSON, API responses, user config) causing brittle automation scripts is a recurring issue alongside environment/tooling friction.
- Decision: Build a clean, zero-external-dependency Python schema & data-linting CLI (`data_guard.py` + tests) that validates JSON/CSV records against simple rules and reports exact line/field errors, while recording setup and uninstall details in `.env`.
