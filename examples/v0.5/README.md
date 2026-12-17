# nanoRSI v0.5 — archived

The v0.5 core (the Harness²-shaped task-level recursion: base rollout → INV/DOM
proposals → probe → behavioural contrast → compose → final → blind selection), its
tests, the LAB + OpenCode adapter and its kernel specification and charter. Kept as the
historical record behind the three published LAB studies in
[`examples/results/harness2-lab-nanorsi/`](../results/harness2-lab-nanorsi/); it does not
run on the current core.

- `core/` — the sixteen modules as they were at v0.5.0 (the tags on the 0.5.0 release
  carry the runnable tree)
- `tests/` — the offline loop, judge, core and architecture tests of that core
- `lab_opencode/` — the LAB benchmark adapter through OpenCode
- [`docs/v0.5/`](../../docs/v0.5/) — `SPECIFICATION.md` and `PROJECT_CHARTER.md` of v0.5

Why it was replaced: its selection signal (a model's behavioural contrast without ground
truth) did not track the benchmark's own scores — 2 of 5 `mitigates` verdicts pointed
the wrong way and 3 of 3 `neutral` verdicts missed real gains — and its recursion was
per task, so no improved system carried into a next generation. v0.6 keeps the ledger,
the model client and the command protocol and rebuilds the loop around objective
validation; see [`docs/specification.md`](../../docs/specification.md).
