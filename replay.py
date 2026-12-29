"""Replay the published Terminal-Bench pilot offline, without installing nanoRSI."""
import argparse
import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    if sys.version_info < (3, 11):  # noqa: UP036 - users run this before installing the package
        sys.exit("nanoRSI needs Python 3.11 or newer. Try: python3.11 replay.py")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, metavar="DIR",
                        help="also reconstruct the frozen r1B harness in a new directory (requires Git)")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(root / "src"))
    from nanorsi.ledger import LedgerError

    pilot = root / "examples/results/terminal-bench-v0.7/collect.py"
    try:
        runpy.run_path(str(pilot))["main"](args.export)
    except (LedgerError, OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"Cannot replay the pilot: {error}")
