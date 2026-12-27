# nanoRSI report — mini

mode `recursive` · 2 generations × 2 children · model `glm-5.3` · runner `command` · frozen · 164 ledger events

## Test split — scored once, after freeze

| harness | graded / tasks | mean reward | 95% band | mean steps | agent time |
| --- | ---: | ---: | --- | ---: | ---: |
| seed | 4 / 6 | 0.750 | [0.250, 1.000] | 29.0 | 63 min |
| final | 6 / 6 | 0.667 | [0.333, 1.000] | 27.5 | 43 min |

- **final − seed: +0.0 pp** over 4 paired tasks (95% band +0.0 to +0.0), 0W/4T/0L

## Generations — val split, parent re-measured in the same session

| gen | failure families | parent val | children: hypothesis → val vs parent | improver self-edit | decision |
| --- | --- | ---: | --- | --- | --- |
| 1 | malformed_tool_call_format, empty_observation_panic_loop, unverified_premature_done, timeout_from_overengineered_method, read_requirements_only_once | 3/4 | c1: If the harness states the exact JSON action format in tool guidance and re-injects a short format reminder after repeate → val 2/4 vs parent 3 (rejected)<br>c2: If the agent is told that a command exiting 0 with empty output means success-with-no-output (or all output already seen → val 2/4 vs parent 3 (rejected) | — | **stall** |
| 2 | self_verification_weakened_criteria, action_format_breakdown_loop, done_step_malformed_preamble | 1/3 | c1: If the agent is told to derive its verification checks from the task statement's exact stated criteria (exact values, un → val 1/2 vs parent 1 (rejected)<br>c2: If the agent has a single static, concrete statement of the correct one-line JSON action syntax plus a rule to vary (nev → val 0/2 vs parent 1 (rejected) | lessons.md, improver.md | **stall** |

Budget used: 48 rollouts · 7 improver calls · 7,691,040 input / 370,950 output tokens
