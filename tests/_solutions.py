"""Reference solutions for the shipped smoke tasks, as shell commands run in the sandbox.
Tests use them to prove the checks accept correct work; the offline stub agent runs them too."""
SOLUTIONS = {
    "wordcount": r'''python3 - <<'P'
import collections, os, re
counts = collections.Counter(re.findall(r"[a-z0-9']+", open("notes.txt").read().lower()))
top = [w for w, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:3]]
os.makedirs("out", exist_ok=True)
open("out/top3.txt", "w").write("".join(w + "\n" for w in top))
P''',
    "csv-to-json": r'''python3 - <<'P'
import csv, json
rows = [{"name": r["name"], "age": int(r["age"]), "city": r["city"]} for r in csv.DictReader(open("data.csv"))]
open("data.json", "w").write(json.dumps(rows, indent=2))
P''',
    "fix-stats": r'''python3 - <<'P'
s = open("stats.py").read()
s = s.replace("/ (len(values) + 1)", "/ len(values)")
s = s.replace("    return ordered[len(ordered) // 2]\n", "    middle = len(ordered) // 2\n    return ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2\n")
open("stats.py", "w").write(s)
P''',
    "rotate-logs": r'''cat > rotate.sh <<'P'
#!/usr/bin/env bash
set -euo pipefail
n="${1:-3}"
mkdir -p archive
ls -1tr logs | head -n "$n" | while read -r f; do
  stamp=$(date -r "logs/$f" +%Y%m%d-%H%M%S)
  mv "logs/$f" "archive/$f-$stamp"
done
P
chmod +x rotate.sh''',
    "env-diff": r'''python3 - <<'P'
def load(name):
    out = {}
    for line in open(name):
        line = line.strip()
        if line and not line.startswith("#"):
            key, _, value = line.partition("=")
            out[key] = value
    return out
a, b = load("a.env"), load("b.env")
lines = [f"{k}={a.get(k, '')}|{b.get(k, '')}" for k in sorted(set(a) | set(b)) if a.get(k, "") != b.get(k, "")]
open("diff.txt", "w").write("\n".join(lines) + "\n")
P''',
    "dedupe-errors": r'''python3 - <<'P'
seen, out = set(), []
for line in open("app.log"):
    if " ERROR " in line:
        message = line.split(" ", 1)[1].rstrip("\n")
        if message not in seen:
            seen.add(message)
            out.append(message)
open("errors.log", "w").write("\n".join(out) + "\n")
P''',
    "rename-photos": r'''python3 - <<'P'
import csv, os
for row in csv.DictReader(open("mapping.csv")):
    os.rename(os.path.join("photos", row["old"]), os.path.join("photos", row["new"]))
P''',
    "size-report": r'''python3 - <<'P'
import os
rows = []
for root, _dirs, files in os.walk("data"):
    for name in files:
        path = os.path.join(root, name)
        size = os.path.getsize(path)
        if size > 1000:
            rows.append((path, size))
rows.sort(key=lambda row: (-row[1], row[0]))
open("report.txt", "w").write("".join(f"{path} {size}\n" for path, size in rows))
P''',
}
