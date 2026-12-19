# Tool guidance

- `bash` runs one command or a short pipeline. Long output is truncated in the middle: prefer narrow commands (`grep`, `head`, `wc`, `tail`).
- `bash` calls are killed at a hard 300-second timeout, and a blocked command eats the whole wall-clock budget. Assume any command may hang: prefer `timeout 60 <cmd>` (choose the shortest useful bound), and background anything meant to keep running: `nohup <cmd> > run.log 2>&1 & echo $! > run.pid`, then poll with `tail run.log` / `ps -p $(cat run.pid)`.
- `read` a file before you `edit` it; `edit` replaces text that must occur exactly once in the file.
- `write` replaces the whole file; use it for new files.
- Each `bash` call is a separate shell: `cd` and variables do not persist between calls. Use absolute paths or chain with `&&`.
- Make shell scripts executable (`chmod +x`) before you run them.
