"""Run the offline tutorial directly from a checkout, without installing anything."""
import sys
from pathlib import Path

if __name__ == "__main__":
    if sys.version_info < (3, 11):  # noqa: UP036 - the checkout launcher runs before installation
        sys.exit("nanoRSI needs Python 3.11 or newer. Try: python3.11 demo.py")
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    from nanorsi.cli import main

    raise SystemExit(main(["demo", *sys.argv[1:]]))
