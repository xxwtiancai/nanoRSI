"""Task manifest: the frozen set of work items and the split each one belongs to.

Splits are declared before a run and never change during it. The train split is the
evolve set: the search may measure it as often as it likes. The val and test splits — and a
holdout split, where the workspace has one — exist only to be scored once, after a freeze,
and nothing in the search ever reads them."""
from __future__ import annotations

import json
from pathlib import Path

SPLITS = ("train", "val", "test", "holdout")
REQUIRED = ("train", "val", "test")   # a workspace need not hold tasks out


class TaskError(ValueError):
    pass


def load_tasks(root: Path, manifest: str) -> list[dict]:
    path = Path(root) / manifest
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise TaskError(f"cannot read task manifest {path}: {error}") from error
    if not isinstance(data, dict) or data.get("schema_version") != 2 or not isinstance(data.get("tasks"), list):
        raise TaskError("manifest must have schema_version 2 and a tasks list")
    tasks, seen = [], set()
    for row in data["tasks"]:
        if not isinstance(row, dict):
            raise TaskError("every task must be an object")
        task_id = row.get("task_id")
        if not isinstance(task_id, str) or not task_id or task_id in seen:
            raise TaskError(f"task_id missing or duplicated: {task_id!r}")
        seen.add(task_id)
        if not isinstance(row.get("instruction"), str) or not row["instruction"].strip():
            raise TaskError(f"{task_id}: instruction required")
        if row.get("split") not in SPLITS:
            raise TaskError(f"{task_id}: split must be one of {', '.join(SPLITS)}")
        setup = row.get("setup", "")
        if not isinstance(setup, str):
            raise TaskError(f"{task_id}: setup must be a shell command string")
        extra = row.get("extra", {})
        if not isinstance(extra, dict):
            raise TaskError(f"{task_id}: extra must be an object")
        tasks.append({"task_id": task_id, "split": row["split"], "instruction": row["instruction"].strip(),
                      "setup": setup, "extra": extra})
    if not tasks:
        raise TaskError("manifest has no tasks")
    missing = [split for split in REQUIRED if not by_split(tasks, split)]
    if missing:
        raise TaskError(f"manifest split(s) empty: {', '.join(missing)}")
    return tasks


def by_split(tasks: list[dict], split: str) -> list[dict]:
    if split not in SPLITS:
        raise TaskError(f"unknown split {split!r}")
    return [task for task in tasks if task["split"] == split]


def split_ids(tasks: list[dict]) -> dict[str, list[str]]:
    """{split: [task_id]} in manifest order — what the ledger records as the frozen split."""
    return {split: [task["task_id"] for task in tasks if task["split"] == split] for split in SPLITS}
