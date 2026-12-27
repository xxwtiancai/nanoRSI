# nanoRSI report — recursive

mode `recursive` · 3 generations × 2 children · model `glm-5.3` · runner `command` · frozen · 324 ledger events

## Test split — scored once, after freeze

| harness | graded / tasks | mean reward | 95% band | mean steps | agent time |
| --- | ---: | ---: | --- | ---: | ---: |
| seed | 9 / 10 | 0.444 | [0.111, 0.778] | 28.9 | 58 min |
| final | 10 / 10 | 0.400 | [0.100, 0.700] | 21.6 | 55 min |

- **final − seed: -11.1 pp** over 9 paired tasks (95% band -33.3 to +0.0), 0W/8T/1L

## Generations — val split, parent re-measured in the same session

| gen | failure families | parent val | children: hypothesis → val vs parent | improver self-edit | decision |
| --- | --- | ---: | --- | --- | --- |
| 1 | mixed_prose_json_actions, blocking_long_commands, trusting_unverified_recovery, task_ends_without_checking_deliverable | 2/6 | c1: invalid edit — HarnessError: reply must list 1-2 editable files, each followed by its fenced full content<br>c2: If the agent wraps every potentially long-running command in `timeout` and backgrounds servers/builds with output files, → val 4/5 vs parent 2 (adopted) | — | **accept** → g1/c2 |
| 2 | non_json_action_replies, step_budget_wasted_on_reference_runs, finish_on_partial_spec, retry_loop_instead_of_alternate_path | 3/5 | c1: If the agent is told (in its system prompt, reinforced by a periodic loop reminder) that every reply must be exactly one → val 2/4 vs parent 2 (rejected)<br>c2: If the agent is told to never launch the known-slow original workload as a full run near the end of the budget, but inst → val 3/5 vs parent 3 (rejected) | lessons.md, improver.md | **stall** |
| 3 | malformed_action_replies, degenerate_output_loop_under_long_context, accepting_unverified_or_approximate_results, wasted_time_on_slow_reference_run, narrative_prepended_to_done | 4/6 | c1: If reply-format guidance lives in tool_guidance.md as a concrete pre-send check at the decision point (before emitting e → val 4/6 vs parent 4 (rejected)<br>c2: If the context per step stays small (lower tool_output_chars and fewer remembered steps) and the agent is told to re-que → val 2/6 vs parent 4 (rejected) | lessons.md, improver.md | **stall** |

## What the loop changed in the harness

- generation 1 (g1/c2): `memory.md, tool_guidance.md` — If the agent wraps every potentially long-running command in `timeout` and backgrounds servers/builds with output files, then it will no longer lose the entire step budget to one hung foreground command and validation pa

Improver calls that failed: 1 (see the ledger)

Budget used: 98 rollouts · 11 improver calls · 12,932,303 input / 535,927 output tokens
