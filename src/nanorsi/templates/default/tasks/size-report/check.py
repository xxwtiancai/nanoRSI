"""Checks for size-report. Usage: check.py <sandbox>. Prints one JSON line {"checks": [[name, ok], ...]}."""

import json
import sys
from pathlib import Path

WANT = "data/f/g.bin 3000\ndata/a.bin 2000\ndata/b/d.bin 1500"


def main() -> None:
    path = Path(sys.argv[1]) / "report.txt"
    text = path.read_text().rstrip("\n") if path.is_file() else None
    checks = [["report.txt exists", text is not None],
              ["files over 1000 bytes, size descending, ties by path", text == WANT]]
    print(json.dumps({"checks": checks}))


if __name__ == "__main__":
    main()
