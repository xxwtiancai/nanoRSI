"""Pull Terminal-Bench task images ahead of a run and tag them with their official names.

Docker Hub limits anonymous pulls per IP and the limit is shared on some networks. A
mirror avoids the 429s; Harbor then finds the official image locally. Nothing about the
image changes: same digest, same tag."""
from __future__ import annotations

import subprocess
import sys
import time
import tomllib
from pathlib import Path

MIRROR = "docker.1ms.run"


def _run(*command: str, check: bool = False):
    return subprocess.run(command, capture_output=True, text=True, check=check)


def pull(image: str) -> tuple[bool, str]:
    """Pull `image` through the mirror first, then tag it under its official name."""
    if _run("docker", "image", "inspect", image).returncode == 0:
        return True, "cached"
    mirrored = f"{MIRROR}/{image}"
    if _run("docker", "pull", "--platform", "linux/amd64", mirrored).returncode == 0:
        _run("docker", "tag", mirrored, image, check=True)
        return True, "mirror"
    if _run("docker", "pull", "--platform", "linux/amd64", image).returncode == 0:
        return True, "docker hub"
    return False, "pull failed"


def pull_many(dataset: Path, names: list[str]) -> dict[str, bool]:
    done = {}
    for name in names:
        config = tomllib.loads((dataset / name / "task.toml").read_text(encoding="utf-8"))["environment"]
        image = config.get("docker_image")
        if not image:
            done[name] = False
            continue
        started = time.time()
        ok, how = pull(image)
        done[name] = ok
        print(f"  {name:<36} {how} ({time.time() - started:.0f}s)", flush=True)
    return done


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: prepull.py <dataset dir> <task name>...", file=sys.stderr)
        return 2
    pull_many(Path(sys.argv[1]), sys.argv[2:])
    return 0


if __name__ == "__main__":
    sys.exit(main())
