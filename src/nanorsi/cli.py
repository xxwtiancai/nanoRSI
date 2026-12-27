"""Offline tutorial, one-command runs and individual research steps."""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__, harness, report, runner, tasks, templates
from . import evolve as loop
from .config import ConfigError
from .config import load as load_config
from .evaluate import EvalError
from .ledger import Ledger, LedgerError
from .model import BudgetExhausted, Model, ModelError, SearchFailed, load_api_key
from .session import Session

FINAL_ROOT = "harness.final"
_TRANSPORT = None  # test seam: a scripted endpoint so offline runs never reach the network

def _workspace(args) -> Path:
    root = Path(args.workspace).resolve()
    if not (root / "nanorsi.toml").is_file():
        raise ConfigError(f"no nanorsi.toml in {root}. Try `nanorsi demo` or `nanorsi new ./lab`")
    return root

def _set_key(text: str, section: str, key: str, value) -> str:
    rendered = json.dumps(value)  # JSON scalars and string arrays are valid TOML values
    pattern = re.compile(rf"(?ms)^\[{re.escape(section)}\]\n(.*?)(?=^\[|\Z)")
    match = pattern.search(text)
    if not match:
        return text.rstrip("\n") + f"\n\n[{section}]\n{key} = {rendered}\n"
    body = match.group(1)
    line = re.compile(rf"(?m)^{re.escape(key)}\s*=.*$")
    body = line.sub(lambda _: f"{key} = {rendered}", body) if line.search(body) else body.rstrip("\n") + f"\n{key} = {rendered}\n"
    return text[:match.start(1)] + body + text[match.end(1):]

def _open(args):
    root = _workspace(args)
    config = load_config(root)
    return root, config, Ledger(root / ".nanorsi" / "ledger.jsonl")

def _model(config, transport=None) -> Model:
    if not (config.model.model and config.model.base_url):
        raise ConfigError("the model is not configured; run `nanorsi configure`")
    return Model(config.model, transport=transport or _TRANSPORT)

def cmd_configure(args) -> str:
    if not (args.model and args.base_url and args.api_key_file):
        raise ConfigError("Provide --model, --base-url and --api-key-file together for a new workspace")
    url = urlsplit(args.base_url)
    if url.scheme not in ("https", "http") or not url.hostname or url.username or url.query or url.fragment:
        raise ConfigError("--base-url needs an HTTP(S) endpoint without credentials or query parameters")
    if args.max_tokens is not None and args.max_tokens <= 0:
        raise ConfigError("--max-tokens must be positive")
    key_file = Path(args.api_key_file).expanduser().resolve()
    load_api_key(str(key_file))
    if args.command == "run":
        if args.workspace.exists():
            raise ConfigError("Choose a new --workspace, or resume the existing one without model options")
        templates.render(args.workspace, goal="Improve the harness for the task set")
    root = _workspace(args)
    path = root / "nanorsi.toml"
    if Ledger(root / ".nanorsi" / "ledger.jsonl").events():
        raise ConfigError("the ledger has started; model settings are frozen for this workspace")
    text = path.read_text(encoding="utf-8")
    for key, value in (("model", args.model), ("base_url", args.base_url), ("api_key_file", str(key_file)),
                       ("thinking", args.thinking), ("max_tokens", args.max_tokens)):
        if value is not None:
            text = _set_key(text, "model", key, value)
    path.write_text(text, encoding="utf-8")
    return f"configured model {args.model} at {args.base_url}"

def _pin(root: Path, config, ledger: Ledger, all_tasks: list[dict]) -> None:
    """On the first run the seed harness and the splits are pinned in the ledger; after that they may not change."""
    tree = harness.read_tree(root / config.harness_root)
    harness.validate(tree)
    digest, splits = harness.digest(tree), tasks.split_ids(all_tasks)
    settings = asdict(config)
    del settings["budget"], settings["model"]["api_key_file"], settings["runner"]["workers"]
    protocol = harness.digest({"settings": json.dumps([settings, all_tasks], sort_keys=True)})
    configured = [row for row in ledger.events() if row.get("event") == "configured"]
    if configured:
        if configured[0]["seed_digest"] != digest:
            raise LedgerError("the seed harness changed after the run started; restore it or start a new workspace")
        if configured[0]["splits"] != splits:
            raise LedgerError("task splits changed after the run started; restore the manifest or start a new workspace")
        if configured[0].get("protocol") != protocol:
            raise LedgerError("run settings or tasks changed. Restore the original files or start a new workspace")
        return
    ledger.append("configured", experiment=config.experiment_id, goal=config.goal, model=config.model.model,
                  runner=config.runner.kind, evolve=asdict(config.evolve), seed_digest=digest, splits=splits,
                  harness=sorted(tree), protocol=protocol)

def _experiment(args):
    if args.command == "run" and any(v is not None for v in (args.model, args.base_url, args.api_key_file,
                                                              args.thinking, args.max_tokens)):
        cmd_configure(args)
    root, config, ledger = _open(args)
    ledger.verify()
    all_tasks = tasks.load_tasks(root, config.manifest)
    model = _model(config, getattr(args, "replay", None))
    if args.command in ("evolve", "run") and not ledger.frozen():
        model.preflight()
    if ledger.count("configured") or args.command in ("evolve", "run", "demo"):
        _pin(root, config, ledger, all_tasks)
    session = Session(config, model, root)
    if args.command == "evolve" and ledger.frozen():
        raise LedgerError("workspace is frozen. Create a new workspace to evolve further")
    try:
        if args.command in ("evolve", "run", "demo") and not ledger.frozen():
            if args.command in ("evolve", "run"):
                print(f"Search · {config.model.model} · {config.evolve.rounds} rounds · "
                      f"up to {config.budget.max_rollouts} rollouts. Generated code runs as your user.",
                      file=sys.stderr, flush=True)
            outcome = loop.evolve(session, all_tasks, notify=_progress)
            if args.command == "evolve":
                return outcome
        if args.command != "eval":
            frozen = _export(session, resume=args.command == "run")
            if args.command == "freeze":
                return frozen
        scored = _score(args, session, all_tasks)
        if args.command == "eval":
            return {**scored, "usage": ledger.usage()}
        count = ledger.verify()
        return f"Verified {count} events. Report: {root / 'reports/report.md'}"
    except BudgetExhausted as error:
        if args.command != "evolve":
            raise ConfigError(f"{error}. Increase [budget] in nanorsi.toml and run again to resume.") from error
        return {**loop.summary(session), "stopped": str(error)}
    finally:
        report.write(root, ledger, config)

def _export(session, resume):
    path = session.workspace / FINAL_ROOT
    prior = next((row for row in session.ledger.events() if row["event"] == "freeze"), None)
    if prior and not resume:
        raise EvalError("this workspace is already frozen")
    if path.is_symlink() or (path.exists() and not prior):
        raise ConfigError(f"Move {path} aside before freezing")
    frozen = prior or loop.freeze(session)
    if not path.exists():
        harness.write_tree(loop.archive(session, frozen["harness"]), path)
    tree = harness.read_tree(path)
    if harness.digest(tree) != frozen["tree_digest"]:
        raise LedgerError(f"Move the changed {path} aside, then run again to restore the selected agent.")
    return {"frozen": True, **frozen, "files": len(tree)}

def _progress(done):
    shown = ", ".join(f"{c['variant']} {c['S']:.1%}" if c["S"] is not None else f"{c['variant']} {c['gate']}"
                      for c in done["candidates"])
    choice = f"selected {done['winner']}" if done["winner"] else "kept the current agent"
    print(f"Round {done['t'] + 1}   {shown} · {choice}", file=sys.stderr, flush=True)

def _score(args, session, all_tasks):
    standing = loop.summary(session)["harness"]
    split, named = getattr(args, "split", "test"), getattr(args, "harness", None)
    labels = named.split(",") if named else list(dict.fromkeys(["seed", standing]))
    scored = {}
    for label in labels:
        if args.command != "eval" and session.ledger.count("eval", job=label, split=split):
            continue
        session.model.preflight()
        result = loop.score(session, label, all_tasks, split)
        graded = result.n_expected - result.missing
        scored[label] = {"S": round(result.S, 4), "graded": graded, "expected": result.n_expected, "C": round(result.C, 1)}
        if args.command != "eval":
            score = f"{result.S:.1%}" if graded else "ungraded"
            print(f"Test      {label:<6} {score}  ({graded}/{result.n_expected} graded)")
    return scored

def _demo(args):
    root = args.workspace
    args.replay = templates.demo(root)
    path = root / "nanorsi.toml"
    text = path.read_text(encoding="utf-8")
    for section, values in {"experiment": {"id": "offline-demo"}, "model": {"model": "offline-demo", "base_url": "offline"},
                            "evolve": {"rounds": 1, "candidates": 1, "explore_slots": 0}}.items():
        for key, value in values.items():
            text = _set_key(text, section, key, value)
    path.write_text(text, encoding="utf-8")
    print("Offline demo · scripted replies, real file checks. No model or API key.", flush=True)
    print("Try one edit: ask the agent to check its work before stopping.", flush=True)
    return _experiment(args)

def cmd_doctor(args) -> str:
    root, config, ledger = _open(args)
    tree = harness.read_tree(root / config.harness_root)
    harness.validate(tree)
    smoke = runner.dry_run(root / config.harness_root)
    splits = tasks.split_ids(tasks.load_tasks(root, config.manifest))
    evaluator = "command" if config.eval_command else "fused into the runner" if config.runner.kind == "command" else "none"
    band = config.evolve.delta if config.evolve.delta is not None else "calibrated at the baseline"
    lines = [f"harness: {len(tree)} files; dry run " + ("ok" if smoke["ok"] else f"FAILED: {smoke['error']}"),
             f"tasks: train {len(splits['train'])}, val {len(splits['val'])}, test {len(splits['test'])}",
             f"runner: {config.runner.kind}; evaluator: {evaluator}",
             f"evolve: T={config.evolve.rounds}, k={config.evolve.trials}, m={config.evolve.candidates}, delta {band}",
             f"ledger: {ledger.verify()} events"]
    for path in (config.constitution, config.briefs):
        if not (root / path).is_file():
            lines.append(f"missing: {path}")
    model = f"{config.model.model} at {config.model.base_url}" if config.model.model and config.model.base_url else "not configured"
    lines.append(f"model: {model}")
    if not smoke["ok"] or any(line.startswith("missing:") for line in lines):
        raise ConfigError("\n".join(lines))
    if args.check_model:
        model_client = _model(config)
        model_client.preflight()
        text, usage = model_client.call([{"role": "user", "content": "Reply with the single word OK."}], max_tokens=8)
        lines.append(f"model replied {text!r} ({usage})")
    return "\n".join(lines)

def _parser():
    parser = argparse.ArgumentParser(prog="nanorsi", description="Improve a terminal agent with a fixed model.",
                                     epilog="First time? Try nanorsi demo. Live runs execute generated Python and Bash.")
    parser.add_argument("--version", action="version", version=f"nanoRSI {__version__}")
    sub = parser.add_subparsers(dest="command")
    demo = sub.add_parser("demo", help="try one round offline with scripted replies")
    demo.add_argument("workspace", nargs="?", type=Path, default=Path("nano-demo"), help="new folder (default: nano-demo)")
    new = sub.add_parser("new", help="create a workspace from the default template")
    new.add_argument("destination", type=Path)
    new.add_argument("--goal", default="Improve the harness for the task set")
    commands = {"configure": "connect a model using a key file", "doctor": "check a trusted workspace and its agent",
                "run": "run or resume a workspace. Add model options to start in a new folder",
                "report": "rebuild the report", "verify": "check the ledger",
                "evolve": "start or resume search only", "freeze": "lock the selected agent",
                "eval": "score frozen agents on held-out tasks"}
    for name, help_text in commands.items():
        command = sub.add_parser(name, help=help_text, description=help_text)
        command.add_argument("--workspace", type=Path, default=Path.cwd(), help="workspace directory (default: current)")
        if name in ("configure", "run"):
            command.add_argument("--model", required=name == "configure", help="model ID for all roles")
            command.add_argument("--base-url", required=name == "configure", help="Chat Completions base URL")
            command.add_argument("--api-key-file", required=name == "configure", help="one-line key file outside the workspace")
            command.add_argument("--thinking", choices=["enabled", "disabled"])
            command.add_argument("--max-tokens", type=int)
        if name == "eval":
            command.add_argument("--split", choices=tasks.SPLITS[1:], default="test")
            command.add_argument("--harness", metavar="LABELS", help="archived harnesses to score, comma separated "
                             "(default: seed and the standing harness)")
        if name == "doctor":
            command.add_argument("--check-model", action="store_true")
    return parser

def main(argv=None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    try:
        if args.command == "new":
            files = templates.render(args.destination, goal=args.goal)
            print(f"created workspace with {len(files)} files; next: nanorsi configure --workspace {args.destination}")
            return 0
        if args.command == "verify":
            _root, _config, ledger = _open(args)
            print(f"ledger: {ledger.verify()} events ok")
            return 0
        if args.command == "report":
            root, config, ledger = _open(args)
            print(report.write(root, ledger, config))
            return 0
        action = {"configure": cmd_configure, "doctor": cmd_doctor, "demo": _demo}.get(args.command, _experiment)
        result = action(args)
        print(json.dumps(result, ensure_ascii=False, indent=1) if isinstance(result, dict) else result)
        return 0
    except KeyboardInterrupt:
        print("Interrupted. Resume a live run with `nanorsi run` in the workspace.", file=sys.stderr)
        return 130
    except (ValueError, OSError, LedgerError, ModelError, EvalError, SearchFailed, BudgetExhausted) as error:
        print(f"nanorsi: {error}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
