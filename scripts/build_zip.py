"""Build the submission ZIP: python scripts/build_zip.py OUTPUT.zip

Takes committed files only, plus the supplied data the application reads. Both lists say what goes in, so a new file
(a secret, a database, an answer file) stays out unless someone adds it here.
"""
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = "data/VAIDH_Agentic_AI_Data_230"
FOLDERS = ["annotations", "docs", "documents", "rag", "story", "units"]
SINGLE = ["README.md", "DATA_FORMAT.md", "dataset_manifest.json", "file_manifest.json", "research/README.md", "common/README.md", "common/cases.json", "common/check.py", "research/questions.jsonl"]


def main(out: Path) -> None:
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout.strip():
        sys.exit("Commit your changes first: the ZIP holds committed files only.")
    names = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True, encoding="utf-8").stdout.splitlines()
    names += [str(p.relative_to(ROOT)) for f in FOLDERS for p in sorted((ROOT / DATA / f).rglob("*")) if p.is_file()]
    names += [f"{DATA}/{x}" for x in SINGLE]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n in names:
            z.write(ROOT / n, f"vaidh/{n}")
    print(f"{out}: {len(names)} files, {out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
