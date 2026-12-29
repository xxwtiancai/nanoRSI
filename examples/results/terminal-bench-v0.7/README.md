# Terminal-Bench 2.0 pilot with GLM-5.3

After two rounds of search, the frozen agent passed **7 of 8 held-out trials**, up from **5 of 8** for the seed. The model weights stayed fixed. Each extra pass came from a different task.

| Held-out task | Seed | Frozen `r1B` |
| --- | ---: | ---: |
| `code-from-image` | 2/2 | 2/2 |
| `constraints-scheduling` | 2/2 | 2/2 |
| `financial-document-processor` | 1/2 | 2/2 |
| `large-scale-text-editing` | 0/2 | 1/2 |
| **Total** | **5/8 (62.5%)** | **7/8 (87.5%)** |
| Mean agent tokens per test trial | 184,650.4 | 160,147.6 |

The difference was **+25 percentage points** with **13.3% fewer tokens per test trial**. This was one run on four distinct tasks. Two trials per task give a limited view of sampling variability. The seed ran first, so conditions could also have changed between evaluations. A larger independent run would be needed to establish a repeatable gain. These results cover this subset only.

## What changed

The search used only `sparql-university` and `regex-log`. In round one, `r0B` flagged truncated command output, added a self-check skill and enabled verification before finishing. In round two, `r1B` kept reminders about missing output in condensed history and added a fallback for replies ending in `done`. It matched `r0B` on training tasks at a lower token cost. The search roles stayed fixed. The comparison measures the combined edits and does not isolate their individual effects.

| Training version | Passed | Mean tokens per graded trial | Decision |
| --- | ---: | ---: | --- |
| Seed | 3/4 | 80,068.2 | Starting point |
| `r0A` | 3/4 | 114,637.8 | Rejected |
| `r0B` | 4/4 | 180,874.0 | Selected |
| `r1A` | 2/4 | 264,557.0 | Rejected |
| `r1B` | 4/4 | 142,478.8 | Selected and frozen |

The [frozen patch](../../benchmarks/terminal_bench/variants/glm53-r1b.patch) is optional. [Apply it to a fresh workspace](../../benchmarks/terminal_bench/#try-a-frozen-harness) to inspect the exact agent. The default seed is unchanged.

## Follow the decisions

The public [ledger](ledger.jsonl) records trial scores, token counts, step counts and the agent's completion flag. The step descriptions and individual check counts below come from our review of the original trajectories and verifier reports. We omit raw conversations, solutions and grader output from the public export. Event numbers refer to the zero-based `seq` field.

### Training · Which edit survived?

1. **A valid query can return the wrong set.** On [SPARQL University](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/sparql-university/instruction.md), the seed's query ran but omitted one qualifying person (event 4). The analyst identified a truncated read and reliance on manual checks. Both candidates added verification guidance. Only `r0B` passed both query trials (57 and 59). It won round one (71) despite using more tokens. The run cannot establish which edit made the difference.
2. **A passing trial can expose wasted work.** On [Regex Log](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/regex-log/instruction.md), `r0B` rejected a plain `done` response at step 19 (event 60). In `r1B`, the same format triggered a check at step 20 and ended the trial at step 27 (106). Across both training tasks, `r1B` matched the incumbent's 4/4 and cut average tokens by 21.2%. The competing `r1A` lost both graph trials. The selector chose `r1B` at event 113 and froze it at 114.

### Held-out work · Did the change transfer?

- **[Financial Document Processor](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/financial-document-processor/instruction.md).** Compare events 128 and 145. The seed finished at step 47 but a wrong amount left one of seven checks failing. The frozen agent loaded its self-check skill at step 30, reached the 60-step cap and passed all seven checks. This is why `finished` and `reward` are separate fields.
- **[Large-Scale Text Editing](https://github.com/harbor-framework/terminal-bench-2/blob/2fd12b88aafdd04a52c298e3940bcb189f9766d6/large-scale-text-editing/instruction.md).** Both `r1B` trials triggered the reminder. One used a disallowed Vim command and passed four of five checks (146). The other passed all five (147). The reminder preceded a file check and a note in the passing trial, with no observed change to the macro logic after the reminder.

**Try reading the cost column by task.** Both tasks with more passes also used more tokens in total. The aggregate reduction came mainly from `code-from-image`, where both agents passed twice. The overall average conceals that trade-off.

## Check the numbers offline

From the repository root with Python 3.11+ and Bash, run

```bash
python3 replay.py
```

The [root command](../../../replay.py) runs this study’s [replay script](collect.py). It verifies the ledger, rebuilds each candidate's training scores from graded trials available at the time, then calls the [selector](../../../src/nanorsi/select.py) and checks both winners against the recorded decisions. It checks the frozen version before counting the held-out trials. Missing, duplicate or premature test trials fail the check.

The export retains all 149 events in order, including rejected edits and interrupted attempts. It omits local paths, raw transcripts, task content, solutions and free-form messages. Its hash chain was rebuilt after redaction. Verification checks consistency of the export. It cannot independently authenticate the private source files or rerun the original graders.

To inspect the selected files without running them, use
`python3 replay.py --export ./r1B` with Git installed. The [export guide](../../benchmarks/terminal_bench/#try-a-frozen-harness)
explains how the seed and the selected tree are checked against their recorded digests.

The selected harness was frozen at event 114. All 16 test trials ran after the freeze, with no retries or missing grades. Each recorded reward was checked against Harbor's result and the task verifier's reward file. One `r1B` trial reached the step limit, but the verifier passed the work on disk. All four failed trials had failed task assertions.

## Run conditions and budget

- **Scope.** The [custom split](split.json) used two training tasks and four held-out tasks. The two validation tasks were unused. We selected the first four eligible tasks from an ordered pool outside the project's previous 50-task health check. All four and both training tasks passed the local reference-solution check. No selected task was dropped or replaced. The split was separate from this search, with no claim about model pretraining exposure.
- **Protocol.** [Run code](https://github.com/xxwtiancai/nanoRSI/commit/f4082c061cd8408f7f1e0c1e8cb6282f299a92ae), GLM-5.3 for all roles, thinking disabled, temperature 0, Harbor 0.28.0, three workers, two rounds, two candidates per round and two trials per task. The selection band of 0.017 is a search setting. The pilot criterion was a strictly positive difference on complete paired results, with no statistical significance claim.
- **Runtime.** On an Apple M1 Pro with 32 GiB of memory, search through final verification took 93 min 19 s on December 27–28, 2026. Setup, image downloads and reference checks were separate.
- **Resources.** The run used 39 of 48 rollout reservations and 23 of 62 search-role calls. Those roles made 94 model calls. Three training attempts stopped when Docker shut down. Their replacements filled the missing slots, leaving 20 graded training trials. The ledger records 6,396,515 input and 349,714 output tokens, including search. Counts for 81 model replies from the interrupted attempts were unavailable, so those totals understate usage. The test comparison includes all agent calls on both sides and excludes search.

## Repeat the protocol

Complete the [model setup](../../../README.md#use-a-model) and [tool checks](../../benchmarks/terminal_bench/#1-check-the-tools) first. Use the GLM-5.3 model ID and an endpoint that serves it. Keep `MODEL_BASE_URL` and `MODEL_KEY_FILE` set in the same shell. Read the [isolation guidance](../../../SECURITY.md) before running generated code.

Start from the original seed in a new workspace. The `nano` profile honors the supplied task lists, and the flags below override its usual scale.

```bash
python examples/benchmarks/terminal_bench/prepare.py prepare ./tb-pilot \
  --profile nano --split-file examples/results/terminal-bench-v0.7/split.json \
  --model glm-5.3 --base-url "$MODEL_BASE_URL" --api-key-file "$MODEL_KEY_FILE" \
  --rounds 2 --candidates 2 --trials 2 --workers 3 --delta 0.017 \
  --max-rollouts 48 --max-calls 62 --runner-timeout-s 4200
nanorsi doctor --workspace ./tb-pilot
```

Check for `train 2, val 2, test 4`, two rounds and two trials per task. The next command calls the model and may incur charges.

```bash
nanorsi run --workspace ./tb-pilot
cat tb-pilot/reports/report.md
```

A new run can generate different proposals. Use fresh held-out tasks for an independent confirmation.
