# nanoRSI report — mini

mode `recursive` · 2 generations × 2 children · model `glm-5.3` · runner `command` · frozen · 90 ledger events

## Test split — scored once, after freeze

| harness | graded / tasks | mean reward | 95% band | mean steps | agent time |
| --- | ---: | ---: | --- | ---: | ---: |
| seed | 4 / 4 | 0.750 | [0.250, 1.000] | 15.2 | 34 min |
| final | 4 / 4 | 0.750 | [0.250, 1.000] | 26.5 | 26 min |

- **final − seed: +0.0 pp** over 4 paired tasks (95% band +0.0 to +0.0), 0W/4T/0L

## Generations — val split, parent re-measured in the same session

| gen | failure families | parent val | children: hypothesis → val vs parent | improver self-edit | decision |
| --- | --- | ---: | --- | --- | --- |
| 1 | finish_without_rechecking_deliverables | 2/2 | c1: If the loop requires re-reading the task statement and re-checking each stated deliverable (location, format, count) rig → val 2/2 vs parent 2 (rejected) | — | **stall** |
| 2 | guessed_completion_without_verification, unverified_single_answer_vs_multi_instance_task, missing_tool_fallback_cost | 1/2 | c1: If the agent is told that a required value containing any guessed/unread segment must be validated against the task's ow → val 1/2 vs parent 1 (rejected)<br>c2: If the agent, before finishing, must check its answer count against the number of instances the task names (disks/subdir → val 1/2 vs parent 1 (rejected) | lessons.md, improver.md | **stall** |

Budget used: 24 rollouts · 6 improver calls · 3,888,550 input / 149,298 output tokens
