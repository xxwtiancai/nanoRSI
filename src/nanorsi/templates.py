"""Create a starter workspace and supply the offline tutorial's scripted replies."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

TEMPLATES = Path(__file__).with_name("templates")


class TemplateError(ValueError):
    pass


def render(destination: Path, *, goal: str) -> list[str]:
    destination = Path(destination)
    if destination.exists():
        raise TemplateError(f"destination already exists: {destination}. Choose a new directory.")
    shutil.copytree(TEMPLATES / "default", destination,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"))
    config_path = destination / "nanorsi.toml"
    text = config_path.read_text(encoding="utf-8").replace('"{{GOAL}}"', json.dumps(goal, ensure_ascii=False))
    text = text.replace('"{{PYTHON}}"', json.dumps(sys.executable))
    config_path.write_text(text, encoding="utf-8")
    return sorted(p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file())

def demo(root: Path):
    """Replay the same responses on each trial. The agent decides when to stop."""
    render(root, goal="Check the deliverable before finishing")
    script = json.loads((TEMPLATES / "demo.json").read_text(encoding="utf-8"))
    path = root / "tasks/manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["tasks"] = [task for task in manifest["tasks"] if task["task_id"] in script["tasks"]]
    path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    def replay(payload):
        messages = payload["messages"]
        turn = sum(msg["role"] == "assistant" for msg in messages)
        for cue, replies in script["replies"].items():
            if turn < len(replies) and any(cue in msg["content"] for msg in messages[:2]):
                return {"choices": [{"message": {"content": json.dumps(replies[turn])}}]}
        raise TemplateError("No scripted reply for this turn. Check the demo template.")

    return replay
