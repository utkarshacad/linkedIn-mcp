"""Entry point for MCP clients: works no matter what directory the client starts it from.

    python run_server.py          -> runs the MCP server (stdio)
    python run_server.py login    -> opens a browser window so you can sign in to LinkedIn once
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import runpy  # noqa: E402

runpy.run_module("linkedin_mcp", run_name="__main__")
