import sys
from pathlib import Path

# The isolated CLI and MCP ignore PYTHONDONTWRITEBYTECODE, including in read checkouts.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ork.cli import main

main()
