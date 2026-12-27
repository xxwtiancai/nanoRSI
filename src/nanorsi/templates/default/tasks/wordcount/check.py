"""Checks for wordcount. Usage: check.py <sandbox>. Prints one JSON line {"checks": [[name, ok], ...]}."""

import json
import re
import sys
from collections import Counter
from pathlib import Path


def expected(text: str) -> list[str]:
    counts = Counter(re.findall(r"[a-z0-9']+", text.lower()))
    return [word for word, _count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:3]]


def main() -> None:
    root = Path(sys.argv[1])
    out = root / "out" / "top3.txt"
    raw = out.read_text() if out.is_file() else ""
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    want = expected((root / "notes.txt").read_text())
    checks = [["out/top3.txt exists", out.is_file()],
              ["exactly three lines", len(lines) == 3],
              ["the three most frequent words, ties alphabetical", lines == want],
              ["one lowercase word per line, no stray text",
               bool(lines) and raw == "".join(word + "\n" for word in lines) and lines == [w.lower() for w in lines]]]
    print(json.dumps({"checks": checks}))


if __name__ == "__main__":
    main()
