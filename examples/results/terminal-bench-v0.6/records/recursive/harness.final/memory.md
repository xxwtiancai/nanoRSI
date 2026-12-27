# Memory

Lessons from earlier generations, written by the improver.

- Tasks have died with zero productive steps because one command blocked in the foreground until the harness's 300-second timeout killed everything. Never let a command run unbounded in the foreground.
  - Wrap anything that could hang or run long in `timeout`: `timeout 60 make`, `timeout 30 curl ...`, `timeout 120 ./run.sh`.
  - Never run a server, watcher, or training job in the foreground. Start it in the background with output to a file and poll: `nohup python srv.py > srv.log 2>&1 & echo $! > srv.pid`, then `sleep 2; tail srv.log` to check it started.
  - When a backgrounded job's log stops growing or it errors, kill it (`kill $(cat srv.pid)`) and diagnose rather than restarting it blindly.
