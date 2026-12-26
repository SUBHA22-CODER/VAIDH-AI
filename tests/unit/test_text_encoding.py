"""Windows reads text files in a local code page unless told otherwise. The supplied data is UTF-8."""
import ast

from vaidh.config import ROOT


def test_every_text_file_is_read_and_written_as_utf8():
    missing = []
    for folder in ("src", "scripts", "experiments", "tests"):
        for f in (ROOT / folder).rglob("*.py"):
            for c in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                if not isinstance(c, ast.Call):
                    continue
                name = getattr(c.func, "attr", getattr(c.func, "id", ""))
                given = {k.arg for k in c.keywords}
                if (name in ("read_text", "write_text") or "text" in given and name in ("run", "Popen")) and "encoding" not in given:
                    missing.append(f"{f.relative_to(ROOT)}:{c.lineno}")
    assert missing == []
