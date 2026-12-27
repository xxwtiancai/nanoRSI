"""Checks for csv-to-json. Usage: check.py <sandbox>. Prints one JSON line {"checks": [[name, ok], ...]}."""

import json
import sys
from pathlib import Path

WANT = [{"name": "Ada Lovelace", "age": 36, "city": "London"},
        {"name": "Lin, Tao", "age": 41, "city": "Beijing"},
        {"name": "Grace Hopper", "age": 85, "city": "New York"}]


def main() -> None:
    path = Path(sys.argv[1]) / "data.json"
    data = None
    try:
        data = json.loads(path.read_text()) if path.is_file() else None
    except ValueError:
        pass
    rows = data if isinstance(data, list) else []
    checks = [["data.json exists and is valid JSON", data is not None],
              ["one object per data row with the parsed values", rows == WANT],
              ["age is an integer and keys follow the header order",
               bool(rows) and all(isinstance(row.get("age"), int) and not isinstance(row.get("age"), bool)
                                  and list(row) == ["name", "age", "city"] for row in rows)]]
    print(json.dumps({"checks": checks}))


if __name__ == "__main__":
    main()
