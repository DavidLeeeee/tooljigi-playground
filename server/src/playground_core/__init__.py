"""tooljigi-playground core: pure Python (no FastAPI, no Windows APIs, no LangChain at import time).

Folders follow AI-Docs/10-tooljigi-integration.md:

* ``integration/`` - the part a real application needs (tooljigi setup + attaching it).
* ``tools/``       - plain tool functions; tooljigi is never imported here.
* ``demo/``        - Playground-only observation and demo features (console, approvals UI,
  Effects tools, policy editing, tamper buttons). Not needed to adopt tooljigi.
"""

__version__ = "0.1.0"
