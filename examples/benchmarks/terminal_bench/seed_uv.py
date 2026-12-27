"""Put the uv that Terminal-Bench's test scripts install at verify time into a local cache, so that a
verifier does not depend on the network to install it.

    python examples/benchmarks/terminal_bench/seed_uv.py [--cache ~/.cache/nanorsi] [--dataset DIR]

Every task's `tests/test.sh` pins a uv version (`curl -LsSf https://astral.sh/uv/<version>/install.sh |
sh`) and then calls `uvx`. On a network where that download is intermittent, the verifier cannot run and
the trial is ungraded. For each version pinned in the dataset the release archive is downloaded once,
checked against its published SHA-256, and `uv`, `uvx` and the installer's own `env` script are written
under `<cache>/uv/<version>/`. `harbor_agent.prepare_verifier` copies them into the container before the
verifier runs; the task's own install line then finds nothing left to download. No task file is modified."""
from __future__ import annotations

import argparse
import hashlib
import io
import re
import sys
import tarfile
import time
import urllib.request
from pathlib import Path

PIN = re.compile(r"astral\.sh/uv/([0-9][0-9A-Za-z.\-]*)/install\.sh")
TARGET = "x86_64-unknown-linux-gnu"  # every prebuilt task image is amd64
RELEASE = "https://github.com/astral-sh/uv/releases/download"
ENV_SCRIPT = """#!/bin/sh
# add binaries to PATH if they aren't added yet
# affix colons on either side of $PATH to simplify matching
case ":${PATH}:" in
    *:"$HOME/.local/bin":*)
        ;;
    *)
        # Prepending path in case a system-installed binary needs to be overridden
        export PATH="$HOME/.local/bin:$PATH"
        ;;
esac
"""  # what `install.sh` of this uv writes to ~/.local/bin/env, verbatim


def versions(dataset: Path) -> list[str]:
    """The uv versions the dataset's test scripts pin."""
    found = set()
    for script in dataset.glob("*/tests/test.sh"):
        found.update(PIN.findall(script.read_text(encoding="utf-8", errors="replace")))
    return sorted(found)


def _fetch(url: str, attempts: int = 4) -> bytes:
    for attempt in range(attempts):  # urllib reads the host's proxy settings; a reset download is retried
        try:
            with urllib.request.urlopen(url, timeout=300) as response:
                return response.read()
        except OSError as error:
            if attempt == attempts - 1:
                raise SystemExit(f"could not download {url}: {error}")
            time.sleep(5 * (attempt + 1))
    raise AssertionError


def seed(version: str, cache: Path) -> Path:
    """<cache>/uv/<version>/ holding uv, uvx and env; downloaded and verified only when it is not there yet."""
    folder = cache / "uv" / version
    if all((folder / name).is_file() for name in ("uv", "uvx", "env")):
        return folder
    name = f"uv-{TARGET}.tar.gz"
    archive = _fetch(f"{RELEASE}/{version}/{name}")
    expected = _fetch(f"{RELEASE}/{version}/{name}.sha256").decode().split()[0]
    if hashlib.sha256(archive).hexdigest() != expected:
        raise SystemExit(f"{name} does not match its published SHA-256")
    folder.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for binary in ("uv", "uvx"):
            member = next((item for item in tar if item.isfile() and item.name.endswith("/" + binary)), None)
            stream = tar.extractfile(member) if member else None
            if stream is None:
                raise SystemExit(f"{name} is missing the {binary} executable")
            with stream:
                (folder / binary).write_bytes(stream.read())
            (folder / binary).chmod(0o755)
    (folder / "env").write_text(ENV_SCRIPT, encoding="utf-8")
    return folder


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cache", default="~/.cache/nanorsi")
    parser.add_argument("--dataset", required=True, help="the downloaded Terminal-Bench task directory")
    args = parser.parse_args()
    cache = Path(args.cache).expanduser()
    pinned = versions(Path(args.dataset))
    if not pinned:
        raise SystemExit("no test script in the dataset pins a uv version; nothing to seed")
    for version in pinned:
        folder = seed(version, cache)
        print(f"uv {version}: {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
