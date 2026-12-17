"""Checks for env-diff. Usage: check.py <sandbox>. Prints one JSON line {"checks": [[name, ok], ...]}."""

import json
import sys
from pathlib import Path

WANT = "API_URL=https://api.example.com|https://api.example.com/\nDB_HOST=localhost|db.internal\nRETRIES=|3"


def main() -> None:
    path = Path(sys.argv[1]) / "diff.txt"
    text = path.read_text().rstrip("\n") if path.is_file() else None
    checks = [["diff.txt exists", text is not None],
              ["one sorted key=a|b line per differing key", text == WANT]]
    print(json.dumps({"checks": checks}))


if __name__ == "__main__":
    main()
