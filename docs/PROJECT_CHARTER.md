# nanoRSI Charter

nanoRSI is a minimal, auditable implementation of recursive self-improvement with the
model frozen, written from scratch on the Python standard library — for RSI what
minimind is for LLM training: small enough to read in an afternoon, complete enough to
run the whole process, honest enough to be believed.

## Mission

Two tracks under one name:

1. **Engineering track — the loop.** A frozen model, a harness it acts through, and an
   improver that edits the harness from execution evidence — and whose own instructions
   sit in the same harness and pass the same gate. The framework must stay runnable end
   to end (`new → configure → evolve → freeze → eval → report → verify`) and must be
   evaluated on a benchmark the field recognises, scored by the benchmark's own checks,
   before any claim is made.
2. **Research track — the living notes.** A daily document of RSI papers classified on
   the two axes of the 1,250-paper RSI survey (arXiv 2607.07663), kept under
   `docs/research/notes/`.

## What "real" means here

- **The run is real.** An agent executes tasks in a benchmark's own environment and the
  benchmark's own tests produce every score. No model's opinion decides anything.
- **The improvement is real.** A harness is kept only when it passes strictly more
  validation tasks than its parent, measured in the same session. The test split is
  scored once, after a freeze, and never feeds back.
- **The recursion is real and measurable.** The improver may rewrite itself. The
  iterative mode — the same loop with the improver frozen — is the control that prices
  what the recursion adds; the result is reported whichever way it falls.

## Constraints that define "nano"

Standard library only. Core at most 2,500 lines, modules at most 300, functions at most
50. One model for the agent and the improver. The default profile completes in about an
hour and a half on one idle laptop (86 minutes, measured); larger profiles state their
measured durations. Every rollout, score, improver call, generation and freeze is a hash-chained
ledger event; reports are derived views. Validation scores drive selection and are the
only scores the improver sees. Credentials live outside the workspace.

## Honesty rules

Author results are not local reproductions. Negative, null and inconclusive results are
valid and are kept. nanoRSI does not claim general recursive self-improvement,
guaranteed gains, accelerating returns, or a hardened sandbox. A task whose own
reference solution does not pass on the running machine is excluded before any split is
drawn, and the exclusion is published. Upstream code is borrowed by mechanism shape,
never copied; licenses are checked before anything is borrowed (Harness² Apache-2.0;
Terminal-Bench and Harbor Apache-2.0).

## Scope boundaries

The executor and the evaluator are workspace commands behind fixed protocols; the core
never contains benchmark- or substrate-specific code. The agent loop is fixed code: the
improver changes text and policy, and nothing the model writes is executed by the loop
itself. Local execution is trusted; this is not a sandbox.
