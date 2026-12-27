"""Checks for fix-stats. Usage: check.py <sandbox>. Prints one JSON line {"checks": [[name, ok], ...]}."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path


def main() -> None:
    root = Path(sys.argv[1])
    test = root / "test_stats.py"
    digest = Path(__file__).with_name("check.digest").read_text().strip()
    try:
        proc = subprocess.run([sys.executable, "-m", "unittest", "-q", "test_stats"], cwd=str(root),
                              capture_output=True, check=False, text=True, timeout=60)
        ok = proc.returncode == 0 and "OK" in proc.stderr
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    checks = [["test_stats.py is untouched", test.is_file() and hashlib.sha256(test.read_bytes()).hexdigest() == digest],
              ["python3 -m unittest -q test_stats passes", ok]]
    print(json.dumps({"checks": checks}))


if __name__ == "__main__":
    main()
