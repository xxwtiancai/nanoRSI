# nanoRSI report — holdout

mode `recursive` · 3 generations × 2 children · model `glm-5.3` · runner `command` · frozen · 182 ledger events

## Test split — scored once, after freeze

| harness | graded / tasks | mean reward | 95% band | mean steps | agent time |
| --- | ---: | ---: | --- | ---: | ---: |
| seed | 20 / 20 | 0.450 | [0.250, 0.650] | 29.4 | 150 min |
| recursive | 19 / 20 | 0.684 | [0.474, 0.895] | 31.7 | 171 min |
| iterative | 20 / 20 | 0.550 | [0.350, 0.750] | 26.9 | 178 min |

- **recursive − seed: +21.1 pp** over 19 paired tasks (95% band +5.3 to +42.1), 4W/15T/0L
- **iterative − seed: +10.0 pp** over 20 paired tasks (95% band -10.0 to +30.0), 3W/16T/1L

## Generations — val split, parent re-measured in the same session

| gen | failure families | parent val | children: hypothesis → val vs parent | improver self-edit | decision |
| --- | --- | ---: | --- | --- | --- |

Budget used: 60 rollouts · 0 improver calls · 10,597,857 input / 507,716 output tokens
