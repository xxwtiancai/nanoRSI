"""Command line: new → configure → evolve → freeze → eval → report / verify / doctor."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import evolve as loop, harness, report, scoring, tasks, templates
from .config import ConfigError, load_config
from .ledger import Ledger, LedgerError
from .model import Model, ModelError

FINAL_ROOT = "harness.final"
_TRANSPORT = None  # test seam: a scripted endpoint so offline runs never reach the network


def _workspace(args) -> Path:
    root = Path(args.workspace).resolve()
    if not (root / "nanorsi.toml").is_file():
        raise ConfigError(f"no nanorsi.toml in {root}")
    return root


def _set_key(text: str, section: str, key: str, value) -> str:
    rendered = json.dumps(value)  # JSON scalars and string arrays are valid TOML values
    pattern = re.compile(rf"(?ms)^\[{re.escape(section)}\]\n(.*?)(?=^\[|\Z)")
    match = pattern.search(text)
    if not match:
        return text.rstrip("\n") + f"\n\n[{section}]\n{key} = {rendered}\n"
    body = match.group(1)
    line = re.compile(rf"(?m)^{re.escape(key)}\s*=.*$")
    body = line.sub(f"{key} = {rendered}", body) if line.search(body) else body.rstrip("\n") + f"\n{key} = {rendered}\n"
    return text[:match.start(1)] + body + text[match.end(1):]


def cmd_configure(args) -> str:
    root = _workspace(args)
    path = root / "nanorsi.toml"
    if Ledger(root / ".nanorsi" / "ledger.jsonl").events():
        raise ConfigError("the ledger has started; model settings are frozen for this workspace")
    key_file = Path(args.api_key_file).expanduser()
    if not key_file.is_file():
        raise ConfigError(f"api key file not found: {key_file}")
    text = path.read_text(encoding="utf-8")
    for key, value in (("model", args.model), ("base_url", args.base_url), ("api_key_file", str(key_file)),
                       ("thinking", args.thinking), ("max_tokens", args.max_tokens)):
        if value is not None:
            text = _set_key(text, "model", key, value)
    path.write_text(text, encoding="utf-8")
    return f"configured model {args.model} at {args.base_url}"


def _open(args):
    root = _workspace(args)
    config = load_config(root / "nanorsi.toml")
    return root, config, Ledger(root / ".nanorsi" / "ledger.jsonl")


def _model(config) -> Model:
    return Model(config.model, transport=_TRANSPORT)


def _seed(root: Path, config, ledger, all_tasks: list[dict]) -> dict:
    """The seed harness. On the first run it and the splits are pinned in the ledger; after that they may not change."""
    tree = harness.read_tree(root / config.harness_root)
    harness.validate(tree)
    if config.experiment.mode == "recursive" and harness.IMPROVER_PROMPT not in tree:
        raise ConfigError(f"recursive mode needs {harness.IMPROVER_PROMPT} in the seed harness")
    digest, splits = loop.tree_digest(tree), tasks.split_ids(all_tasks)
    configured = [row for row in ledger.events() if row.get("event") == "configured"]
    if configured:
        if configured[0]["seed_digest"] != digest:
            raise LedgerError("the seed harness changed after the run started; restore it or start a new workspace")
        if configured[0]["splits"] != splits:
            raise LedgerError("task splits changed after the run started; restore the manifest or start a new workspace")
    else:
        ledger.append("configured", experiment=config.experiment_id, goal=config.goal, mode=config.experiment.mode,
                      generations=config.experiment.generations, children=config.experiment.children,
                      seed=config.experiment.seed, model=config.model.model, runner=config.runner.kind,
                      seed_digest=digest, splits=splits, harness=sorted(tree))
    return tree


def cmd_evolve(args) -> dict:
    root, config, ledger = _open(args)
    ledger.verify()
    if ledger.frozen():
        raise LedgerError("workspace is frozen; create a new workspace to evolve further")
    all_tasks = tasks.load_tasks(root, config.tasks_manifest)
    seed = _seed(root, config, ledger, all_tasks)
    progress = []

    def note(record: dict) -> None:
        progress.append({"generation": record["generation"], "decision": record["decision"], "chosen": record["chosen"]})
        print(f"[generation {record['generation']}] {record['decision']}"
              + (f" -> {record['chosen']}" if record["chosen"] else ""), flush=True)

    session = loop.Session(config, _model(config), root, ledger)
    try:
        result = loop.evolve(session, all_tasks, seed, notify=note)
        outcome = {"final_label": result["final_label"], "generations": progress}
    except loop.BudgetExhausted as error:
        outcome = {"generations": progress, "stopped": str(error)}
        print(f"[stopped] {error}", flush=True)
    report.write(root, ledger, config)
    return {**outcome, "usage": ledger.usage()}


def cmd_freeze(args) -> dict:
    root, config, ledger = _open(args)
    ledger.verify()
    if ledger.frozen():
        row = [item for item in ledger.events() if item.get("event") == "freeze"][-1]
        return {"frozen": True, "note": "already frozen", "label": row["label"], "tree_digest": row["tree_digest"]}
    all_tasks = tasks.load_tasks(root, config.tasks_manifest)
    seed = _seed(root, config, ledger, all_tasks)
    label, tree = loop.standing(loop.Session(config, _model(config), root, ledger), seed)
    harness.validate(tree)
    harness.write_tree(tree, root / FINAL_ROOT)
    digest = loop.tree_digest(tree)
    ledger.append("freeze", label=label, tree_digest=digest, tree=tree, harness=sorted(tree),
                  generations=ledger.count("generation"))
    return {"frozen": True, "label": label, "digest": digest, "components": len(tree)}


def cmd_eval(args) -> dict:
    root, config, ledger = _open(args)
    ledger.verify()
    all_tasks = tasks.load_tasks(root, config.tasks_manifest)
    trees = {"seed": _seed(root, config, ledger, all_tasks)}
    freezes = [row for row in ledger.events() if row.get("event") == "freeze"]
    if freezes:
        trees["final"] = freezes[-1]["tree"]
    for item in args.harness:  # NAME=DIR: a harness frozen elsewhere, e.g. on a holdout split
        name, _, directory = item.partition("=")
        trees[name] = harness.read_tree(directory)
        harness.validate(trees[name])
    labels = args.labels.split(",")
    unknown = [label for label in labels if label not in trees]
    if unknown:
        raise LedgerError(f"nothing to evaluate for {', '.join(unknown)}"
                          + ("; run `nanorsi freeze` first" if "final" in unknown else ""))
    session = loop.Session(config, _model(config), root, ledger)
    summary = {}
    for label in labels:
        rows = session.evaluate(tasks.by_split(all_tasks, args.split), trees[label], f"{label}/{args.split}", args.split)
        summary[label] = {"graded": sum(row["graded"] for row in rows), "tasks": len(rows),
                          "passed": scoring.passed(rows)}
    report.write(root, ledger, config)
    return {**summary, "usage": ledger.usage()}


def cmd_doctor(args) -> str:
    root, config, _ledger = _open(args)
    tree = harness.read_tree(root / config.harness_root)
    harness.validate(tree)
    policy = harness.policy(tree)
    splits = tasks.split_ids(tasks.load_tasks(root, config.tasks_manifest))
    evaluator = "command" if config.eval_command else "fused into the runner" if config.runner.kind == "command" else "none"
    lines = [f"harness: {len(tree)} components ok (max_steps {policy['max_steps']})",
             f"tasks: train {len(splits['train'])}, val {len(splits['val'])}, test {len(splits['test'])}",
             f"runner: {config.runner.kind}, evaluator: {evaluator}", f"improver: {config.experiment.mode}"]
    if args.check_model:
        text, usage = _model(config).call([{"role": "user", "content": "Reply with the single word OK."}], max_tokens=8)
        lines.append(f"model: replied {text!r} ({usage})")
    return "\n".join(lines)


def _parser():
    parser = argparse.ArgumentParser(prog="nanorsi", description="A minimal recursive harness-improvement loop.")
    sub = parser.add_subparsers(dest="command", required=True)
    new = sub.add_parser("new", help="create a workspace from the default template")
    new.add_argument("destination", type=Path)
    new.add_argument("--goal", default="Improve the harness for the task set")
    for name in ("configure", "evolve", "freeze", "eval", "report", "verify", "doctor"):
        command = sub.add_parser(name)
        command.add_argument("--workspace", type=Path, default=Path.cwd())
        if name == "configure":
            command.add_argument("--model", required=True)
            command.add_argument("--base-url", required=True)
            command.add_argument("--api-key-file", required=True)
            command.add_argument("--thinking", choices=["enabled", "disabled"])
            command.add_argument("--max-tokens", type=int)
        if name == "eval":
            command.add_argument("--split", choices=list(tasks.SPLITS), default="test")
            command.add_argument("--labels", default="seed,final", help="harnesses to score, comma separated")
            command.add_argument("--harness", action="append", default=[], metavar="NAME=DIR",
                                 help="score an extra harness from a directory (repeatable)")
        if name == "doctor":
            command.add_argument("--check-model", action="store_true")
    return parser


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "new":
            files = templates.render(args.destination, goal=args.goal)
            print(f"created workspace with {len(files)} files; next: nanorsi configure --workspace {args.destination}")
            return 0
        if args.command == "verify":
            root, _config, ledger = _open(args)
            print(f"ledger: {ledger.verify()} events ok")
            return 0
        if args.command == "report":
            root, config, ledger = _open(args)
            print(report.write(root, ledger, config))
            return 0
        result = {"configure": cmd_configure, "evolve": cmd_evolve, "freeze": cmd_freeze,
                  "eval": cmd_eval, "doctor": cmd_doctor}[args.command](args)
        print(json.dumps(result, ensure_ascii=False, indent=1) if isinstance(result, dict) else result)
        return 0
    except (ConfigError, LedgerError, ModelError, harness.HarnessError, tasks.TaskError, scoring.EvalError,
            templates.TemplateError, loop.BudgetExhausted) as error:
        print(f"nanorsi: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
