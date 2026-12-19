# nanoRSI report — iterative

mode `iterative` · 3 generations × 2 children · model `glm-5.3` · runner `command` · frozen · 320 ledger events

## Test split — scored once, after freeze

| harness | graded / tasks | mean reward | 95% band | mean steps | agent time |
| --- | ---: | ---: | --- | ---: | ---: |
| seed | 10 / 10 | 0.500 | [0.200, 0.800] | 25.0 | 51 min |
| final | 10 / 10 | 0.700 | [0.400, 1.000] | 19.1 | 38 min |

- **final − seed: +20.0 pp** over 10 paired tasks (95% band -20.0 to +60.0), 3W/6T/1L

## Generations — val split, parent re-measured in the same session

| gen | failure families | parent val | children: hypothesis → val vs parent | improver self-edit | decision |
| --- | --- | ---: | --- | --- | --- |
| 1 | malformed_json_actions, retry_loop_on_dead_end, long_command_timeout_wasted, no_self_check_before_done | 2/6 | c1: If the harness explicitly mandates one JSON action line per reply with no prose and no bundled done, then rejected steps → val 3/6 vs parent 2 (adopted)<br>c2: invalid edit — HarnessError: reply must list 1-2 editable files, each followed by its fenced full content | — | **accept** → g1/c1 |
| 2 | json_action_malformed, blocking_command_no_timeout, step_waste_manual_paging, finish_without_full_verification | 4/5 | c1: If the agent writes backslash-heavy or multi-line shell commands to a script file with the write tool instead of embeddi → val 4/5 vs parent 4 (rejected)<br>c2: If the harness gives an explicit rule to wrap every potentially long-running foreground command in `timeout` and backgro → val 3/5 vs parent 4 (rejected) | — | **stall** |
| 3 | malformed_action_json, hung_long_running_commands, give_up_write_notes_instead_of_solution, unverified_guessed_answer | 3/5 | c1: If replies whose commands contain multi-line or quote-heavy shell code are avoided by writing them to script files with  → val 3/4 vs parent 3 (rejected)<br>c2: If every command that can block (servers, watchers, interactive programs) is wrapped in a timeout or started in the back → val 2/4 vs parent 2 (rejected) | — | **stall** |

## What the loop changed in the harness

- generation 1 (g1/c1): `systemprompt.md, memory.md` — If the harness explicitly mandates one JSON action line per reply with no prose and no bundled done, then rejected steps and silently dropped tool calls fall, so val passes rise because fewer steps are burned on format e

Improver calls that failed: 1 (see the ledger)

Budget used: 98 rollouts · 9 improver calls · 11,442,306 input / 483,930 output tokens
