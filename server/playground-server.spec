# PyInstaller: the sidecar as a folder (onedir) that the Tauri app ships in resources/server/.
# Build: uv run --with pyinstaller pyinstaller playground-server.spec --noconfirm
from PyInstaller.utils.hooks import collect_all, collect_submodules

datas, binaries, hiddenimports = [], [], []
for package in (
    "playground_core", "playground_server", "tooljigi", "tool_rbac", "tool_args", "tool_budget", "tool_approve",
    "tool_locker", "tool_logger", "langchain", "langchain_core", "langgraph", "langchain_anthropic",
    "langchain_openai", "langchain_google_genai", "tiktoken_ext",
):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hiddenimports += h
hiddenimports += collect_submodules("keyring.backends") + ["send2trash", "mss", "psutil", "uvicorn.lifespan.off"]
if __import__("sys").platform == "win32":
    hiddenimports += collect_submodules("pywinauto") + ["win32gui", "win32con", "comtypes"]

a = Analysis(
    ["src/playground_server/__main__.py"],
    pathex=["src"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="playground-server", console=True, upx=False)
coll = COLLECT(exe, a.binaries, a.datas, name="playground-server", upx=False)
