"""Build the research library: python scripts/ingest_data.py [--data-dir PATH]"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from vaidh.config import get_settings  # noqa: E402
from vaidh.ingest import ingest_corpus  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--data-dir")
a = p.parse_args()
s = get_settings()
print(ingest_corpus(Path(a.data_dir) if a.data_dir else s.data, s.corpus_db))
