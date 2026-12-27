"""Checks for rename-photos. Usage: check.py <sandbox>. Prints one JSON line {"checks": [[name, ok], ...]}."""

import json
import sys
from pathlib import Path

EXPECT = {"2024-05-01_beach.jpg": "photo IMG_0001", "IMG_0002.jpg": "photo IMG_0002",
          "2024-05-01_hike.jpg": "photo IMG_0003", "2024-05-02_dinner.jpg": "photo IMG_0004", "IMG_0005.jpg": "photo IMG_0005"}


def main() -> None:
    photos = Path(sys.argv[1]) / "photos"
    got = {p.name: p.read_text().strip() for p in photos.iterdir() if p.is_file()} if photos.is_dir() else {}
    checks = [["exactly the mapped files were renamed", sorted(got) == sorted(EXPECT)],
              ["file contents are intact", got == EXPECT]]
    print(json.dumps({"checks": checks}))


if __name__ == "__main__":
    main()
