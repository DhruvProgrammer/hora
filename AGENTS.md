# AGENTS.md

## Project Overview
This workspace (`C:\Users\MR.PC\Desktop\hora`) hosts a Python CLI utility designed to validate messy input data (CSV/JSON/configs) with clear, actionable error diagnostics—addressing a top 2026 Python automation pain point where scripts fail silently or crash with opaque tracebacks on malformed inputs.

## Architecture & Conventions
- Keep the tool self-contained, modular, and clean with explicit type hints and clear error messages.
- Follow the workspace layout:
  - `AGENTS.md`: Agent roles, conventions, and workflow rules.
  - `CONTEXT.md`: Current project context, decisions, and environment notes.
  - `MEMORY.md`: Running log of findings, design choices, and lessons learned.
  - `.env`: Configuration and dependency/cleanup tracking variables for easy removal.
- Prefer dedicated file tools (`write`, `edit`, `read`, `glob`, `grep`) over shell commands unless testing or running Python.

## Verification & Quality Bar
- Run unit tests / CLI checks via `shell` (`python`) after edits and fix any issues found.
- Keep changes surgical, well-documented, and easy to uninstall or clean up.
