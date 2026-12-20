"""Fetch only the five data files from the published assignment archive."""

import sys
import urllib.request
import zipfile
from hashlib import sha256
from io import BytesIO
from pathlib import Path

URL = (
    "https://raw.githubusercontent.com/Inito-Team/hiring-assignments/"
    "main/crash-report-categoriser/sample-data.zip"
)
DIGEST = "ba437ea287cbe01bfcf9acd67eedfad20a75c6078d4c4d291d5efcd539365da0"
FILES = ["labelled-sample.txt"] + [f"reports-week{i}.txt" for i in range(1, 5)]


def main():
    dest = Path(__file__).resolve().parents[1] / "data"
    dest.mkdir(exist_ok=True)
    if any((dest / name).exists() for name in FILES):
        raise SystemExit("Found existing sample files in data/. Move them first to replace them.")
    if len(sys.argv) > 1:
        raw = Path(sys.argv[1]).read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=60) as response:
            raw = response.read()
    if sha256(raw).hexdigest() != DIGEST:
        raise SystemExit(
            "The sample archive changed. Check the assignment and extract it manually."
        )
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        for name in FILES:
            target = dest / name
            with target.open("xb") as out:
                out.write(archive.read("crash-report-categoriser/data/" + name))
            print(target)


if __name__ == "__main__":
    main()
