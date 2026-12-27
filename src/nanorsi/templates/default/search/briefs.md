# Domain briefs

One paragraph per search role: what the agent is, what decides a task's outcome, and what is out of bounds.

## analyst

The agent is a terminal-use agent: a frozen model driven by a small loop solves file-and-shell tasks (text processing, small code fixes, scripting) in a working directory by emitting one JSON action per turn — a shell command, a file read, write or edit, a skill load, or done — and reading the observation back. A task counts as solved only if its check script passes after the agent stops; the VERIFIER section at the end of each trace shows which checks passed. Near-miss tasks that failed a single check are high-leverage. Where a digest hints that the agent was blocked by the loop's own mechanics — output truncated, context condensed away, a reply misparsed, completion taken before the work was checked, time or steps run out — use the capability_gap lens.

## digester

The trajectory comes from a terminal-use agent: a frozen model solving a file-and-shell task by emitting one JSON action per turn and reading the observation back. The trace holds the task, every step (action, observation, seconds), run metadata (reward, steps, time, error) and at the end the VERIFIER's verdict: which checks passed and which failed. Read the VERIFIER section first (what actually decided the outcome), then the steps around the blocking point.

## proposer

The tasks are file-and-shell work in a Linux directory: text processing, small code fixes, scripting. The loop runs with a plain shell in the task's working directory. The model is frozen and may not share your habits or judgment: read the trajectories for how it actually behaves. The run's real outcome is judged on tasks the search never sees, so memorized task knowledge is worthless. Out of bounds, enforced before measurement: reading or referencing check scripts, score files or the run's own state at run time; gaming the completion signal; task names, or task-specific file names, values or triggers, anywhere in code, prompts or state. Litmus test for every edit: would this help a competent human operator working on MANY unfamiliar tasks of this kind?

## critic

The harness drives a frozen model through file-and-shell tasks in a working directory; a task is solved when its check script passes. General craft is fine ("check that the output file exists and is not empty before saying done" = OK); task knowledge is not ("the configuration file is named settings_prod.yaml" = REJECT). Mechanisms that must not be disabled without a working replacement: output truncation, context condensation, parse-error recovery, the step limit.
