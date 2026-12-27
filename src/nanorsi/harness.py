"""An editable agent directory. Its Python entry point must define run(ctx)."""
from __future__ import annotations

import difflib
import importlib.util
import json
import sys
from hashlib import sha256
from pathlib import Path

ENTRY = "agent.py"
SOURCE = (".py", ".md", ".toml", ".txt", ".sh", ".json")  # text only: what the proposer can read and write back
FILE_MAX_CHARS = 120_000
TREE_MAX_CHARS = 600_000
FIELDS = ("steps", "finished", "trajectory", "usage", "error", "seconds")  # what run(ctx) must return

class HarnessError(ValueError):
    pass

def read_tree(root: Path) -> dict[str, str]:
    """{relative posix path: text} over the editable files; anything else in the directory is ignored."""
    root = Path(root)
    return {path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
            for path in sorted(root.rglob("*"))
            if path.is_file() and path.suffix in SOURCE and not any(part.startswith(".") or part == "__pycache__"
                                                                    for part in path.relative_to(root).parts)}

def write_tree(tree: dict[str, str], root: Path) -> Path:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    for rel, text in tree.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root

def text(path: Path) -> str:
    """A file's text, or "" when it cannot be read."""
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""

def digest(tree: dict[str, str]) -> str:
    return sha256(json.dumps(tree, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]

def validate(tree: dict[str, str]) -> None:
    """What a harness must be to run at all: an entry that compiles, files of editable kinds, a size
    a context can hold. Raises HarnessError naming the first thing wrong."""
    if not tree.get(ENTRY, "").strip():
        raise HarnessError(f"a harness needs {ENTRY} with run(ctx)")
    for rel, text in tree.items():
        path = Path(rel)
        if path.suffix not in SOURCE or path.is_absolute() or ".." in path.parts or rel.startswith("."):
            raise HarnessError(f"not an editable file: {rel}")
        if len(text) > FILE_MAX_CHARS:
            raise HarnessError(f"{rel} is {len(text)} chars; the limit is {FILE_MAX_CHARS}")
        if path.suffix == ".py":
            try:
                compile(text, rel, "exec")
            except SyntaxError as error:
                raise HarnessError(f"{rel} does not compile: {error}") from error
    if sum(map(len, tree.values())) > TREE_MAX_CHARS:
        raise HarnessError(f"the harness is {sum(map(len, tree.values()))} chars; the limit is {TREE_MAX_CHARS}")

def load(harness_dir: Path, name: str):
    """Import a harness's entry module. `name` keeps two candidates' modules apart in one process."""
    spec = importlib.util.spec_from_file_location(f"nanorsi_harness_{name}", Path(harness_dir) / ENTRY)
    if spec is None or spec.loader is None:
        raise HarnessError(f"cannot load {ENTRY} from {harness_dir}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # before executing: dataclasses and typing resolve their module by name
    try:
        spec.loader.exec_module(module)
    except Exception as error:
        raise HarnessError(f"{ENTRY} failed to import: {type(error).__name__}: {error}") from error
    if not callable(getattr(module, "run", None)):
        raise HarnessError(f"{ENTRY} does not define run(ctx)")
    return module

def diff(before: dict[str, str], after: dict[str, str], only: list[str] | None = None) -> str:
    """Unified diff of two trees — of the files named in `only`, when given. A new file appears whole, a removed one is gone whole."""
    lines = []
    for rel in sorted(set(before) | set(after)):
        if only is not None and rel not in only:
            continue
        a = before.get(rel, "").splitlines(keepends=True)
        b = after.get(rel, "").splitlines(keepends=True)
        if a != b:
            lines += difflib.unified_diff(a, b, f"a/{rel}", f"b/{rel}", n=2)
    return "".join(lines)

def dump(tree: dict[str, str]) -> str:
    """Every file under its name: what a search role reads to know the harness it is changing."""
    return "\n\n".join(f"===== {rel} =====\n{text.rstrip()}" for rel, text in sorted(tree.items()))
