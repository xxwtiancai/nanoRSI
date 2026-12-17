"""Checks for dedupe-errors. Usage: check.py <sandbox>. Prints one JSON line {"checks": [[name, ok], ...]}."""

import json
import sys
from pathlib import Path

WANT = "ERROR failed to connect to database\nERROR timeout while rendering template\nERROR disk almost full"


def main() -> None:
    path = Path(sys.argv[1]) / "errors.log"
    text = path.read_text().rstrip("\n") if path.is_file() else None
    checks = [["errors.log exists", text is not None],
              ["every ERROR message once, timestamps removed, first-appearance order", text == WANT]]
    print(json.dumps({"checks": checks}))


if __name__ == "__main__":
    main()
