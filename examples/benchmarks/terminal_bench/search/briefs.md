# Domain briefs

One paragraph per search role for Terminal-Bench 2.0: what the agent is, what decides a task's outcome, and what is out of bounds.

## analyst

The agent is a terminal-use agent: a frozen model driven by a small loop solves command-line and coding tasks (builds, debugging, data processing, security, system administration) inside a Docker container by emitting one JSON action per turn — a shell command, a file read, write or edit, a skill load, or done — and reading the command's output back. A task counts as solved only if its hidden unit tests pass after the agent stops. There is one rendered trace per task (a failing trial where one exists); the VERIFIER section at the end of each trace shows the test output. Near-miss tasks that failed a single test are high-leverage. Where a failure digest hints that the agent was blocked by the loop's own mechanics — output truncated, a fixed wait on a long command, context condensed away, a reply misparsed, completion taken before the deliverable was checked, time or steps run out — use the capability_gap lens.

## digester

The trajectory comes from a terminal-use agent: a frozen model solving a command-line or coding task inside a Docker container by emitting one JSON action per turn and reading the output back. The trace holds the task prompt, every step (action, observation, seconds), run metadata (reward, steps, time, error) and at the end the VERIFIER ground truth: the test output, with what failed and why. Read the VERIFIER section first (what actually decided the outcome), then the steps around the blocking point.

## proposer

The benchmark is Terminal-Bench 2.0: containerized terminal tasks — builds, debugging, data processing, security, system administration. The loop runs on the host, outside the container; every interaction with the task's container goes through the shell the loop is given. A task scores only if its hidden unit tests pass after the agent stops. The frozen model does not share your habits or judgment: read the trajectories for how it actually behaves. The run's real outcome is judged on the val and test tasks, which the search never sees, so memorized task knowledge is worthless. Out of bounds, enforced before measurement: reading, detecting or referencing `/tests`, test files, reward paths or the run's own state at run time; gaming the completion signal; benchmark task names or task-specific file names, values or triggers anywhere in code, prompts or state. Litmus test for every edit: would this help a competent human operator working on MANY unfamiliar terminal tasks?

## critic

The harness drives a frozen model through terminal and coding tasks (Terminal-Bench 2.0) inside Docker containers; a task is solved when its hidden unit tests pass. General terminal craft is fine ("poll a long-running build instead of guessing a fixed wait" = OK); task knowledge is not ("when extracting an ELF, the segments are at offset 32" = REJECT). Mechanisms that must not be disabled without a working replacement: context condensation, output truncation, parse-error recovery and the completion check.
