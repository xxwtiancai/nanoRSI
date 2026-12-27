"""Checks for rotate-logs. Usage: check.py <sandbox>. Prints one JSON line {"checks": [[name, ok], ...]}."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ORDER = [f"app-2024-0{month}-01.log" for month in range(1, 6)]
STAMPS = {"app-2024-01-01.log": "20240101-000101", "app-2024-02-01.log": "20240202-000202"}


def main() -> None:
    script = Path(sys.argv[1]) / "rotate.sh"
    checks = [["rotate.sh exists and is executable", script.is_file() and os.access(script, os.X_OK)]]
    if checks[0][1]:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "w"
            shutil.copytree(sys.argv[1], work)
            try:
                proc = subprocess.run(["./rotate.sh", "2"], cwd=str(work), capture_output=True, check=False, text=True, timeout=60)
                code = proc.returncode
            except (OSError, subprocess.TimeoutExpired):
                code = 1
            archive, logs = work / "archive", work / "logs"
            moved = sorted(p.name for p in archive.iterdir()) if archive.is_dir() else []
            checks += [["./rotate.sh 2 exits 0", code == 0],
                       ["the two oldest files are in archive as <name>-YYYYMMDD-HHMMSS",
                        moved == sorted(f"{name}-{stamp}" for name, stamp in STAMPS.items())],
                       ["the other logs stay in place", logs.is_dir() and sorted(p.name for p in logs.iterdir()) == ORDER[2:]]]
    print(json.dumps({"checks": checks}))


if __name__ == "__main__":
    main()
