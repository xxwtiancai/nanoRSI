# Running nanoRSI safely

**Run live experiments in a disposable, isolated environment.** The search can
rewrite `harness/agent.py`. nanoRSI imports that Python code and calls its
`run(ctx)` with the permissions of the current user. A candidate can read files,
use the network and start processes that your account can access.

## What runs where

| Operation | Code that runs |
| --- | --- |
| `nanorsi demo` | The bundled example uses scripted model replies and runs local commands and checks. |
| `nanorsi doctor` | A local dry run imports and calls the workspace's agent with a scripted reply. Adding `--check-model` also contacts your endpoint and may incur charges. |
| Local search and evaluation | Agent code, Bash commands, task setup and checks run on the host. The directory named `sandbox` is a working directory. |
| Terminal-Bench | Harbor runs task commands in a container. The Python agent still runs in the host's Harbor process. |

Only open workspaces you trust. Review the seed, setup commands, evaluator and
runner configuration before starting. The critic and dry run can catch some
bad proposals. They cannot enforce filesystem, process or network isolation.

## Protect credentials and task data

- Use `nanorsi configure --api-key-file` with a private file outside the workspace
  and repository. The configuration stores its path. Code running as your user
  may still read the file or inherit your environment.
- Use a trusted endpoint and a limited credential with a provider-side spending
  cap. Live runs can send task text, source, command output and traces to the
  configured model. Keep unrelated secrets out of the environment.
- Limit mounts, network access and compute resources outside the agent process.
  Keep private answers and grading infrastructure in a separate trust domain.
- Inspect logs, transcripts, configuration and reports before sharing. Remove
  sensitive data from any copies you distribute. Keep the originals private.

## Reading results

The search uses `train`. Freezing ends the search and permits one evaluation
per archived harness on each held-out split. These rules govern the normal
workflow. Local code with the same permissions can access those files directly.

`nanorsi verify` checks the ledger's hash chain. Someone with write access can
replace the ledger or its artifacts. Preserve a separate trusted copy when you
need an independent audit.

## Reporting a vulnerability

Please use a private GitHub security advisory. Include the version, sanitized
configuration and a minimal reproduction. Omit credentials and benchmark answers.
