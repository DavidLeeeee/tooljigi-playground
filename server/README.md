# tooljigi-playground server

The Python side of tooljigi-playground: tools, tooljigi gates, the AI agent and the logs.
The desktop app starts it as a sidecar; for development run it with `uv run playground-server --dev`.

- `src/playground_core/integration/` — what a real app needs to use tooljigi (two files).
- `src/playground_core/tools/`, `src/playground_server/tools/` — plain tool functions (no tooljigi).
- `src/playground_core/demo/` — Playground-only: console, approvals, Effects tools, policy editor.

See `../AI-Docs/`.
