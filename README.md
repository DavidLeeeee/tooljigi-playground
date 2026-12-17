# tooljigi-playground

**See [tooljigi](https://github.com/DavidLeeeee/tooljigi) decide every AI tool call.** A Windows desktop app where an AI agent works on your PC through real tools (files, apps, screenshots, web, a fake mailbox and bank), and you watch each call go through the gates: who asked, which gate said what, and why.

[한국어](README.ko.md)

![Test screen with the console](docs/screenshot-test.png)

- **Five people, one policy.** An intern who only reads, a staff member who writes, a team lead who deletes and transfers money (with approval), an auditor, and a guest with no role. Switch person and ask the same thing.
- **The console is the point.** Every step is a line: the request, the tools the model was shown, each proposed call, every gate's verdict, the final decision, the tool run, the result. Click a line to see the `Decision` and `CallContext` your own code would receive.
- **Things to try.** A meeting note with a hidden prompt injection; `169.254.169.254`; a 50,000,000 won transfer; tampering with a tool's description (tool-locker); the kill switch in the middle of typing in Notepad; editing one line of the audit log and verifying it.
- **Nothing real leaves your PC.** Mail goes to a fake outbox, money to a fake bank, files stay in one demo folder. Your API key stays in Windows Credential Manager and never reaches a log.

## Where tooljigi goes

The app is built the way we recommend using tooljigi: three places, nothing scattered.

| | File | What it holds |
| --- | --- | --- |
| ① | `tooljigi.toml` (made from the policy screen) | the rules: roles, argument limits, budgets, approvals, audit log |
| ② | [`server/src/playground_core/integration/jigi_setup.py`](server/src/playground_core/integration/jigi_setup.py) | builds the `Jigi`: gates, audit log, how to read the caller |
| ③ | [`server/src/playground_core/integration/connect.py`](server/src/playground_core/integration/connect.py) | one line where tools run (`JigiMiddleware` last), and who is asking |

The tools in `tools/` are plain functions and never import tooljigi: they are checked at the one place every call passes through. The policy screen shows the generated `tooljigi.toml` with a copy button, in a version you can drop into your own project.

## Repository

```
AI-Docs/   design documents (Korean)
server/    Python: API, agent (LangChain), tools, tooljigi gates, logs
app/       Tauri 2 (Rust) + React: the window, tray, kill-switch shortcut, notifications
```

## Run from source

You need Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 22, and for the desktop window Rust and WebView2 (built into Windows 11).

Server and screen in a browser (quickest):

```
uv --directory server sync
uv --directory server run playground-server --dev
```

```
npm --prefix app install
npm --prefix app run dev
```

Open http://127.0.0.1:1420. The dev server listens on 127.0.0.1:8765 with the token `dev-token`.

Desktop app (starts the server itself with `uv run`):

```
npm --prefix app install
npm --prefix app run tauri dev
```

Tests:

```
uv --directory server run pytest -q
npm --prefix app run typecheck
```

## Build the installer

Push a tag `v*` and the Release workflow builds the PyInstaller sidecar and the NSIS installer on Windows, then publishes a GitHub Release with the installer (`tooljigi-playground_<version>_x64-setup.exe`). Locally:

```
uv --directory server run --with pyinstaller pyinstaller playground-server.spec --noconfirm
npm --prefix app run tauri build -- --config src-tauri/tauri.release.conf.json
```

## Security

- The server listens on 127.0.0.1 only, on a random port, and needs a token the app passes on stdin. Requests from other origins are refused.
- API keys are stored with `keyring` (Windows Credential Manager); the screen shows the first 4 characters only. Logs, the console and the problem-report zip are redacted.
- Tools limit themselves as well (defence in depth): paths stay in the demo folder, `fetch_url` re-checks every redirect and refuses private addresses, only apps the Playground opened can be typed into or closed.

Found a problem in tooljigi itself? See [tooljigi's SECURITY.md](https://github.com/DavidLeeeee/tooljigi/blob/main/SECURITY.md).

## Status

0.1: Windows desktop. A lightweight web version (Pyodide, in the browser) is planned; see [AI-Docs/11-web.md](AI-Docs/11-web.md).

## License

[Apache-2.0](LICENSE)
