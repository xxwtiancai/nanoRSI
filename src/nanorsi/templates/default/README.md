# Your nanoRSI workspace

**Already ran the demo?** Open `reports/report.md` and compare the
`verify_before_done` setting in `harness/policy.toml` and `harness.final/policy.toml`.
The demo uses scripted replies. To connect a model, install nanoRSI, then run
`nanorsi new ./lab` from the parent directory and open the new workspace.

## Run with your model

Use a trusted workspace in an isolated environment. The agent can run generated
Python and Bash on this machine. Live requests may incur charges.

From this directory, replace the model name, endpoint and key file below.
Keep the key outside the workspace.

```bash
nanorsi configure --model YOUR_MODEL --base-url https://api.example.com/v1 \
  --api-key-file ~/.nanorsi/keys/provider.key
nanorsi doctor
nanorsi run
```

The search uses `train` tasks to choose changes. It then freezes the selected
agent and evaluates it on `test`. The bundled tasks demonstrate the workflow.

## Inspect the result

- Read `reports/report.md` for scores, costs and decisions.
- Compare the starting files in `harness/` with the selected files in `harness.final/`.
- Run `nanorsi verify` to check the ledger in `.nanorsi/ledger.jsonl`.

To try a different model or seed, create a new workspace. Keep this one for comparison.
