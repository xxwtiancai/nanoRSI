# Contributing

## Local verification

Use Python 3.11 or newer and Bash. From the repository root, install the
checkout in a virtual environment so subprocesses can import the same code.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m unittest discover -v
python -m compileall -q src examples/benchmarks tests
git diff --check
```

The test suite uses scripted model responses. No API key or Docker service is
required. For benchmark setup, see [Terminal-Bench](examples/benchmarks/terminal_bench/).

## Project overview and course

The local site uses the two root READMEs for its project overview. Keep their
commands in sync. For the course, edit both languages in `docs/tutorial/lessons/`.
Keep the exercise and its reference implementation separate in `docs/tutorial/lab/`.
Use the chapter's `<!-- lab -->` marker to place the interactive exercise.
The static reader loads local assets and works when opened directly from disk.

```bash
python3 docs/tutorial/build.py
python3 docs/tutorial/build.py --check
python3 -m unittest tests.test_course -v
```

Regenerate `docs/tutorial/site/data.js` after editing either README, the lessons or the lab.
Open `docs/index.html` locally and check both languages on desktop and mobile.
For a portable copy, run `python3 docs/tutorial/build.py --check --bundle course.zip`
with a new output filename. Only distributed exercises belong in the package.

## Ground rules

1. Add a failing test before changing runtime behavior. Run the suite before committing.
2. Keep the core standard-library-only and within the limits in [the architecture tests](tests/test_architecture.py).
3. Update the [specification](docs/specification.md) when changing a state, module or invariant.
4. Put benchmark adapters in [examples/benchmarks/](examples/benchmarks/). Keep the agent loop in the editable [seed harness](src/nanorsi/templates/default/harness/).
5. Use only `train` for search and selection. Score `val`, `test` and optional `holdout` after freezing, once per harness and split. Label scripted results as demonstrations.

## Commit style

Keep commits focused. Explain why the change is needed in the subject and
describe the decision in the body. Include verification evidence. Use
Git-native Lore trailers such as `Constraint:`, `Rejected:`, `Tested:`,
`Not-tested:`, `Scope-risk:` and `Directive:` where they add value.

When working in parallel, agree on file ownership and preserve each other's
changes. The coordinating maintainer handles integration and review.
