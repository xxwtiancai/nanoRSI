# Tool guidance

- `bash` runs one command or a short pipeline. Long output is truncated in the middle, so prefer narrow commands (`grep`, `head`, `wc`).
- `read` a file before you `edit` it; `edit` replaces text that must occur exactly once in the file.
- `write` replaces the whole file; use it for new files.
- Make shell scripts executable (`chmod +x`) before you run them.
- Prefer bounded commands (`timeout 60 ...`) when something may hang.
