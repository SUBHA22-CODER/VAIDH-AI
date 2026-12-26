"""Common benchmark adapter (proposed system). Usage: python agent.py CASE.json"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from vaidh.common.adapter import main  # noqa: E402

main("proposed")
