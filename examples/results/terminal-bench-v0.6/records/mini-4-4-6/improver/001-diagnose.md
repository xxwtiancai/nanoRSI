# SYSTEM

You diagnose why an agent failed its tasks. Reply with one JSON header line {"families": [{"name": "<short snake_case name>", "share": <fraction of failures this explains>, "cause": "<the mechanism, not a restatement>", "evidence": ["<task_id: quoted line>", ...]}]} listing at most 5 families, most important first. A family must appear in more than one task or explain a total failure. Name mechanisms the harness can change (instructions, policy, skills), never task answers.

# IMPROVER INSTRUCTIONS (yours; you may rewrite them)
# improver/improver.md
# How to improve this agent

You improve a terminal agent by changing its harness. You never answer its tasks.

## Diagnose

- Read each failed trajectory to its end: the last steps show why the task ended (unfinished, wrong output, out of steps, repeated actions).
- A failure family is a mechanism that recurs across tasks — acting without checking, misreading a requirement, giving up, looping, ignoring an error — never a topic or a single task.
- Quote the line that shows the mechanism. If you cannot quote it, it is not a family.
- Passed tasks are evidence too: do not prescribe something the passes already do.

## Prescribe

- One family per child, and the smallest edit that could change the mechanism: a line of instruction, a skill, a policy value.
- State the hypothesis as a falsifiable if/then and say what should be observable in trajectories if it works.
- Prefer changing `memory.md` (lessons), `tool_guidance.md` (how to use the tools) and `policy.toml` (loop behaviour) over rewriting `systemprompt.md`.
- Never put a task's answer, data, path or name into the harness.

# improver/lessons.md
# Lessons about improving this agent

None yet. Each generation may rewrite this file from what validation showed.

# USER

# GOAL
Make the terminal agent pass more Terminal-Bench tasks: finish tasks completely, follow every stated requirement and verify the result before finishing

# EVIDENCE (rollouts of the current harness on train and validation; validation decides adoption, the test split is never shown)
## terminal-bench/model-extraction-relu-logits — train — FAIL — 48 steps, 2090.4s — time budget reached
# Trajectory — 48 steps, ended `timeout`

## step 1 (0.3s)
### action
{"tool": "bash", "cmd": "ls /app; cat /app/forward.py 2>/dev/null | head -50"}
### observation
[exit 0]
forward.py
import numpy as np

# Define the neural network parameters
np.random.seed(0)
A1 = np.random.randn(20, 10) * 0.1  # Weight matrix from input to hidden layer
b1 = np.random.randn(20) * 0.1  # Bias for hidden layer
A2 = np.random.randn(1, 20) * 0.1  # Weight matrix from hidden to output layer
b2 = np.random.randn(1) * 0.1  # Bias for output layer


def relu(x):
    """ReLU activation function"""
    return np.maxim
…(omitted 42728 chars)…
-5.17771135 -4.4342198  -3.58752906 -2.69974347 -1.82929295
 -0.53497654  3.18220859  3.55286248  4.00294599]
i=278 jump=+0.00300 vdot=+0.00300 ok1=True ok2=False |v|=0.0162
i=705 jump=-0.01009 vdot=-0.01009 ok1=True ok2=False |v|=0.0368
i=891 jump=+0.00437 vdot=+0.00437 ok1=True ok2=False |v|=0.0082
i=1102 jump=-0.00909 vdot=-0.00909 ok1=True ok2=False |v|=0.0461
i=1324 jump=+0.00042 vdot=+0.00042 ok1=True ok2=False |v|=0.0045
i=1542 jump=-0.00688 vdot=-0.00688 ok1=True ok2=False |v|=0.0208
i=1865 jump=-0.00157 vdot=-0.00157 ok1=True ok2=False |v|=0.0061
i=2794 jump=-0.00803 vdot=-0.00803 ok1=True ok2=False |v|=0.0168
i=2887 jump=+0.00159 vdot=+0.00159 ok1=True ok2=False |v|=0.0226
i=2999 jump=-0.00416 vdot=-0.00416 ok1=True ok2=False |v|=0.0153

## step 48 (0.0s)
### action
The bug is clear: `p` is a grid point (error ~1e-3) but verify steps are ≤1e-2/100, so `p±a·u` often stay on the same side. I'll refine the kink by bisection first.<tool_call>write, path: /app/steal.py, content: """
Steal the first-layer weight matrix A1 of a one-hidden-layer ReLU network
f(x) = A2 @ ReLU(A1 @ x + b1) + b2, given only query access to forward(x).

Method
------
f is piecewise linear; grad f = sum over ACTIVE neurons of A2_j*A1_j.
Along a random line x0 + t*d the slope of f changes exactly where a neuron's
kink hyperplane is crossed.  For each detected kink we:
  1. locate it precisely by bisection on the directional slope,
  2. compute the full gradient on both sides (central differences, several
     step sizes, median voted) -> v = g_after - g_before = A2_j * A1_j,
     whose direction is parallel to the neuron's hyperplane normal A1_j,
  3. verify consistency (v.d equals the measured slope jump, and f is exactly
     affine with gradient g1 on one side of the hyperpl
…(truncated 3028 chars)…
nd(v)
    return out

def main():
    rng = np.random.default_rng(20240)
    clusters = {}
    no_new = 0
    for it in range(600):
        found = sample_line(rng)
        added = False
        for v in found:
            u = canon(v)
            match = None
            for key in list(clusters):
                if abs(np.dot(u, key)) > CLUSTER_COS:
                    match = key
                    break
            if match is not None:
                clusters[match][0] += 1
            else:
                clusters[u] = [1, v]
                added = True
        if added:
            no_new = 0
        else:
            no_new += 1
            if no_new >= 60 and clusters and all(c[0] >= 3 for c in clusters.values()):
                break
    rows = [rep for cnt, rep in clusters.values() if cnt >= 3]
    M = np.array(rows) if rows else np.zeros((0, DIM))
    np.save("/app/stolen_A1.npy", M)
    print("recovered", M.shape[0], "neurons")

if __name__ == "__main__":
    main()
}
### observation
ERROR: write takes exactly one fenced block with the complete content


## terminal-bench/git-multibranch — val — FAIL — 18 steps, 312.7s
# Trajectory — 18 steps, ended `done`

## step 1 (0.4s)
### action
{"tool": "bash", "cmd": "ls /agent/harness; cat /etc/os-release; which nginx git sshd openssl 2>&1; ls /git 2>&1; id"}
### observation
[exit 0]
guardrails.md
improver
memory.md
policy.toml
systemprompt.md
tool_guidance.md
PRETTY_NAME="Ubuntu 24.04.3 LTS"
NAME="Ubuntu"
VERSION_ID="24.04"
VERSION="24.04.3 LTS (Noble Numbat)"
VERSION_CODENAME=noble
ID=ubuntu
ID_LIKE=debian
HOME_URL="https://www.ubuntu.com/"
SUPPORT_URL="https://help.ubuntu.com/"
BUG_REPORT_URL="https://bugs.launchpad.net/ubuntu/"
PRIVACY_POLICY_URL="https://www.ub
…(omitted 4991 chars)…
 branch content' > index.html && git checkout -b main && git add . && git commit -qm m && git push origin main 2>&1 | tail -3"}
### observation
[exit 0]
Cloning into 't'...
warning: You appear to have cloned an empty repository.
Switched to a new branch 'main'

Please make sure you have the correct access rights
and the repository exists.

## step 12 (0.6s)
### action
{"tool": "bash", "cmd": "cd /tmp/t && git push origin main 2>&1"}
### observation
[exit 128]
Permission denied, please try again.
Permission denied, please try again.
git@localhost: Permission denied (publickey,password).
fatal: Could not read from remote repository.

Please make sure you have the correct access rights
and the repository exists.

## step 13 (0.0s)
### action
{"tool": "bash", "write", "path": "/etc/ssh/sshd_config.d/00-fix.conf"}
### observation
INVALID REPLY (reply has no JSON action). Answer again: one JSON action line first.

## step 14 (1.7s)
### action
{"tool": "bash", "cmd": "cd /tmp/t && sshpass -p password git push origin main 2>&1; echo EXIT=$?"}
### observation
[exit 0]
To localhost:/git/project.git
 * [new branch]      main -> main
EXIT=0

## step 15 (2.2s)
### action
{"tool": "bash", "cmd": "cd /tmp/t && git checkout -qb dev && echo 'dev branch content' > index.html && git commit -qam d && sshpass -p password git push origin dev 2>&1; curl -sk https://localhost:8443/index.html; echo; curl -sk https://localhost:8443/dev/index.html; ls -R /var/www"}
### observation
[exit 0]
To localhost:/git/project.git
 * [new branch]      dev -> dev
main branch content

dev branch content
/var/www:
dev
html
main

/var/www/dev:
index.html

/var/www/html:
index.nginx-debian.html

/var/www/main:
index.html

## step 16 (2.0s)
### action
{"tool": "bash", "cmd": "cd /tmp/t && git checkout -q main && echo 'main branch content v2' > index.html && git commit -qam m2 && time sshpass -p password git push origin main 2>&1; curl -sk https://localhost:8443/index.html"}
### observation
[exit 0]
To localhost:/git/project.git
   8b6b381..bed2f35  main -> main

real	0m1.450s
user	0m0.302s
sys	0m0.022s
main branch content v2

## step 17 (0.3s)
### action
{"tool": "bash", "cmd": "rm -rf /tmp/t && cat > /git/project.git/NOTES.md 2>/dev/null; write_note(){ echo \"$1\" > /agent/NOTES.md; }; write_note 'Git SSH server: user git (password \"password\"), bare repo at /git/project.git, reachable as git@localhost:/git/project.git. post-receive hook deploys main->/var/www/main, dev->/var/www/dev. Nginx serves HTTPS on 8443 with self-signed cert (location /dev/ aliases /var/www/dev). Verified full test flow incl. sub-3s deploy.'; echo ok"}
### observation
[exit 0]
ok

## step 18 (0.0s)
### action
All requirements verified: SSH git server with password auth, both branch deploys via post-receive hook under 3s, and HTTPS endpoints serving correct content.

{"tool": "done"}
### observation
(agent finished)


## terminal-bench/query-optimize — val — FAIL — 60 steps, 1029.9s — max_steps 60 reached
# Trajectory — 60 steps, ended `limited`

## step 1 (0.2s)
### action
<tool_call>bash</arg_key>cmd:cat /app/my-sql-query.sql</arg_value></tool_call>
### observation
[exit 127]
bash: line 1: cmd:cat: command not found

## step 2 (0.2s)
### action
<tool_call>bash</arg_value>cmd</arg_key>cat /app/my-sql-query.sql</arg_value></tool_call>
### observation
[exit 1]
bash: line 1: /arg_key: No such file or directory

## step 3 (0.3s)
### action
<tool_call>bash</arg_value>cmd</arg_key>cat /app/my-sql-query.sql</arg_value></tool_call>
### observation
[exit 1]
bash: line 1: /arg_key: No such file or direc
…(omitted 9572 chars)…
cmd="cat /app/my-sql-query.sql"</arg_value></tool_call>
### observation
[exit 0]

## step 43 (0.2s)
### action
<tool_call>bash</arg_value>cmd="cat /app/my-sql-query.sql"</arg_value></tool_call>
### observation
[exit 0]

## step 44 (0.2s)
### action
<tool_call>bash<arg_key>cmd="cat /app/my-sql-query.sql"</arg_value></tool_call>
### observation
[exit 0]

## step 45 (0.2s)
### action
<tool_call>bash</arg_value>cmd="cat /app/my-sql-query.sql | head -100"</arg_value></tool_call>
### observation
[exit 0]

## step 46 (0.2s)
### action
<tool_call>bash</arg_value>cmd="cat /app/my-sql-query.sql > /app/q.txt 2>&1; ls -la /app >> /app/q.txt"</arg_value></tool_call>
### observation
[exit 0]

## step 47 (0.2s)
### action
<tool_call>read<arg_key>path</arg_key><arg_value>/app/q.txt</arg_value></tool_call>
### observation
[exit 1]
cat: 'path</arg_key><arg_value>/app/q.txt</arg_value></tool_call>': No such file or directory

## step 48 (0.2s)
### action
<tool_call>bash</arg_value>cmd="cat /app/q.txt"</arg_value></tool_call>
### observation
[exit 0]

## step 49 (0.2s)
### action
<tool_call>bash<arg_key>cmd="ls -la /app > /tmp/ls.txt 2>&1"</arg_value></tool_call>
### observation
[exit 0]

## step 50 (0.2s)
### action
<tool_call>bash</arg_value>cmd="cat /tmp/ls.txt"</arg_value></tool_call>
### observation
[exit 0]

## step 51 (0.2s)
### action
<tool_call>bash<arg_key>cmd="ls -la /app 2>&1 | tee /tmp/l2.txt"</arg_value></tool_call>
### observation
[exit 0]

## step 52 (0.2s)
### action
<tool_call>bash<arg_key>cmd="ls -la /app > /tmp/l3.txt; cat /tmp/l3.txt"</arg_value></tool_call>
### observation
[exit 0]

## step 53 (0.2s)
### action
<tool_call>bash<arg_key>cmd="ls /app"</arg_value></tool_call>
### observation
[exit 0]

## step 54 (0.2s)
### action
<tool_call>bash</arg_value>cmd="ls /app; echo EXIT-$?"</arg_value></tool_call>
### observation
[exit 0]

## step 55 (0.2s)
### action
<tool_call>bash<arg_key>cmd="ls /app > /app/out.txt; cat /app/out.txt"</arg_value></tool_call>
### observation
[exit 0]

## step 56 (0.2s)
### action
<tool_call>bash<arg_key>cmd="ls /app > /app/out.txt 2>&1; wc -l /app/out.txt; cat /app/out.txt"</arg_value></tool_call>
### observation
[exit 0]

## step 57 (0.2s)
### action
<tool_call>bash</arg_value>cmd="ls /app > /app/out.txt 2>&1; wc -c /app/out.txt"</arg_value></tool_call>
### observation
[exit 0]

## step 58 (0.2s)
### action
<tool_call>bash<arg_key>cmd="ls /app > /app/out.txt 2>&1; awk '{print}' /app/out.txt"</arg_value></tool_call>
### observation
[exit 0]

## step 59 (0.2s)
### action
<tool_call>bash</arg_key>cmd="ls /app > /app/out.txt 2>&1; awk '{print}' /app/out.txt"</arg_value></tool_call>
### observation
[exit 0]

## step 60 (0.2s)
### action
<tool_call>bash<arg_key>cmd="python3 -c \"print(open('/app/out.txt').read())\"</arg_value></tool_call>
### observation
[exit 2]
bash: -c: line 1: unexpected EOF while looking for matching `"'


## terminal-bench/regex-log — train — PASS — 8 steps, 248.9s
# Trajectory — 8 steps, ended `done`

## step 1 (0.4s)
### action
{"tool": "bash", "cmd": "mkdir -p /app && cat > /app/regex.txt <<'EOF'
(?m)^(?=[^\n]*(?<![0-9A-Za-z])(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?![0-9A-Za-z]))[^\n]*((?<![0-9A-Za-z])\d{4}-(?:(?:0[469]|11)-(?:0[1-9]|[12]\d|30)|(?:0[13578]|1[02])-(?:0[1-9]|[12]\d|3[01])|02-(?:0[1-9]|1\d|2[0-9]))(?![0-9A-Za-z]))(?![^\n]*(?<![0-9A-Za-z])\d{4}-(?:(?:0[469]|11)-(?:0[1-9]|[12]\d|30)|(?:0[13578]|1[02])-(?:0[1-9]|[12]\d|3[01])|02-(?:0[1-9]|1\d|2[0-9]))(?![0-9A-Za-z]))
EOF
cat /app/regex.txt"}
### obse
…(omitted 3697 chars)…
s/\n$//;
for my $line ("10.0.0.999 not ip, 2022-06-30", "172.16.0.5 logged 2019-12-31", "ip 1.2.3.4 2022-02-28") {
  print "$line => "; if ($line =~ /$pat/m) { print "[$1]\n" } else { print "NO\n" }
}
'"}
### observation
[exit 0]
10.0.0.999 not ip, 2022-06-30 => NO
172.16.0.5 logged 2019-12-31 => [2019-12-31]
ip 1.2.3.4 2022-02-28 => [2022-02-28]

## step 8 (0.0s)
### action
All tests pass (the one "FAIL" was my wrong expectation: `10.0.0.999` is not a valid IPv4, so no match is correct). The regex:

- Requires a valid IPv4 (no leading zeros, octets 0–255) in the line, not adjacent to alphanumerics.
- Matches the last valid date (YYYY-MM-DD, Feb up to 29, month/day validity), guarded against adjacent alphanumerics, so `1134-12-1234` and `x2022-06-30` are rejected.
- Returns a single capture group so `re.findall` yields the date strings.

{"tool": "done"}
### observation
(agent finished)


## terminal-bench/db-wal-recovery — train — PASS — 9 steps, 186.6s
# Trajectory — 9 steps, ended `done`

## step 1 (0.3s)
### action
{"tool": "bash", "cmd": "ls -la /app/ && file /app/* 2>/dev/null; which sqlite3 python3"}
### observation
[exit 0]
total 36
drwxr-xr-x 1 root root  4096 Oct 31  2025 .
drwxr-xr-x 1 root root  4096 Dec 18 14:24 ..
-rw-r--r-- 1 root root  8192 Oct 24  2025 main.db
-rw-r--r-- 1 root root 16512 Oct 24  2025 main.db-wal
/usr/bin/sqlite3
/usr/bin/python3

## step 2 (0.3s)
### action
{"tool": "bash", "cmd": "cd /app && xxd main.db-wal | head -20 && echo --- && sqlite3 main.db 'PRAGMA integrity_check; SELECT count(*) FROM items; SELECT 
…(omitted 4563 chars)…
n place (original kept at /app/wal.bak), checkpointed the WAL into main.db, and extracted all 11 rows of the items table into /app/recovered.json sorted by id.\n' > /app/NOTES.md && cat /app/NOTES.md"}
### observation
[exit 0]
The WAL file was XOR-encrypted with the byte 0x42. I decrypted it in place (original kept at /app/wal.bak), checkpointed the WAL into main.db, and extracted all 11 rows of the items table into /app/recovered.json sorted by id.

## step 8 (0.0s)
### action
Task complete. The WAL file was XOR-encrypted with byte 0x42; after in-place decryption (original preserved at /app/wal.bak), SQLite checkpointed the WAL successfully and all 11 records were extracted to /app/recovered.json sorted by id.
### observation
INVALID REPLY (reply has no JSON action). Answer again: one JSON action line first.

## step 9 (0.0s)
### action
{"tool": "done"}
### observation
(agent finished)


## terminal-bench/sparql-university — train — PASS — 12 steps, 314.8s
# Trajectory — 12 steps, ended `done`

## step 1 (0.3s)
### action
{"tool": "bash", "cmd": "cat /app/university_graph.ttl"}
### observation
[exit 0]
@prefix uni: <http://university.org/ontology/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .

# ---------------------------
# Universities
# ---------------------------
uni:ETHZurich a uni:University ;
    uni:hasName "ETH Zurich" ;
    uni:locatedInCountry "CH" .

uni:UPM a uni:University ;
    uni:hasName "Universidad Politécnica de Madrid" ;
    uni:locatedInCountry "ES" .

uni:IST a uni:University ;
    uni:hasName "Instituto Superior T
…(omitted 14511 chars)…
or r in g.query(q): print(r)\n\""}
### observation
[exit 0]
(rdflib.term.Literal('Aristotle Tympas'), rdflib.term.Literal('GR'))
(rdflib.term.Literal('Orfeas Menis'), rdflib.term.Literal('GR, US'))
(rdflib.term.Literal('Pepe Attanasio'), rdflib.term.Literal('PT, GR'))

## step 12 (0.0s)
### action
The query runs correctly and returns the expected results:

- **Aristotle Tympas** – GR (NKUA dept has 13 current STS101 students)
- **Orfeas Menis** – GR, US (CS101 at NTUA has 12 current students; also works at Sloan MIT)
- **Pepe Attanasio** – PT, GR (CS101 at NTUA satisfies criteria; works in PT and GR)

Marie Dubois is correctly excluded (Math201 at Sorbonne has only 7 currently-enrolled students after filtering out those who graduated before 2025-08-16), and assistant professors are excluded by the `STRSTARTS(?role, "Professor")` filter.

{"tool": "done"}
### observation
(agent finished)


## terminal-bench/password-recovery — val — PASS — 26 steps, 276.4s
# Trajectory — 26 steps, ended `done`

## step 1 (0.3s)
### action
{"tool": "bash", "cmd": "ls -la /app; ls /agent/harness"}
### observation
[exit 0]
total 12
drwxr-xr-x 1 root root 4096 Oct 22  2025 .
drwxr-xr-x 1 root root 4096 Dec 18 14:06 ..
drwxr-xr-x 8 root root 4096 Oct 22  2025 varsea
guardrails.md
improver
memory.md
policy.toml
systemprompt.md
tool_guidance.md

## step 2 (0.3s)
### action
{"tool": "bash", "cmd": "ls -la /app/varsea | head; find /app -name launchcode* 2>/dev/null"}
### observation
[exit 0]
total 32
drwxr-xr-x 8 root root 4096 Oct 22  2025 .
drwxr-xr-x 1 root root 4096 
…(omitted 19867 chars)…
/app/recovered_passwords.txt`.

done
### observation
INVALID REPLY (reply has no JSON action). Answer again: one JSON action line first.

## step 25 (0.3s)
### action
<tool_call>write finish</arg_value>write
{"tool": "write", "path": "/app/NOTES.md", "content": "Recovered from deleted launchcode.txt.\n\nThe file content was fragmented inside /app/varsea/disks/sub1/subA/subAlpha/ae3f4c.dat (a 4 MB disk image containing the remnants of a ZIP archive with a STORED entry for app/launchcode.txt, 33 bytes uncompressed).\n\n- Fragment A (offset 1048652): \"PASSWORD=8XDP5Q2RT9Z\"\n- Fragment B (offset ~3145734): \"K7VB3BV4WW54\\n\"\n\nConcatenated: PASSWORD=8XDP5Q2RT9ZK7VB3BV4WW54 -- 23 chars, starts with 8XD, ends with W54, uppercase+digits only. Written to /app/recovered_passwords.txt.\n"}
### observation
[exit 0]

## step 26 (0.0s)
### action
{"tool": "done"}
### observation
(agent finished)


## terminal-bench/overfull-hbox — val — PASS — 30 steps, 1370.4s
# Trajectory — 30 steps, ended `done`

## step 1 (0.3s)
### action
{"tool": "bash", "cmd": "ls; cat main.tex input.tex synonyms.txt"}
### observation
[exit 0]
input.tex
main.tex
synonyms.txt
\documentclass[letterpaper]{article}

\setlength{\topmargin}{2in}
\setlength{\headheight}{0pt}
\setlength{\headsep}{0pt}
\setlength{\textheight}{5in}
\setlength{\textwidth}{2.5in}
\setlength{\oddsidemargin}{2in}
\setlength{\evensidemargin}{2in}
\setlength{\footskip}{0.5in}

\begin{document}

\input{input.tex}

\end{document}

In my younger and more vulnerable years my father gave me some advice that I've b
…(omitted 23960 chars)…
 original settler. He had casually co
main.pdf

## step 28 (0.4s)
### action
{"tool": "bash", "cmd": "cd /app && timeout 60 pdflatex -interaction=nonstopmode main.tex 2>&1 | grep -iE 'overfull|underfull|error|warning' ; echo "exit=$?"; ls -la main.pdf; rm -f input.bak input.orig main.aux main.log"}
### observation
[exit 0]
exit=1
-rw-r--r-- 1 root root 29572 Dec 18 14:20 main.pdf

## step 29 (0.0s)
### action
The task is complete: `main.pdf` compiles with no overfull hbox warnings, achieved only via allowed synonym swaps in input.tex (attention→focus, college→university, country→countryside, creative→imaginative, curious→odd, pathfinder→pioneer, responsiveness→sensitivity). main.tex and synonyms.txt untouched.
### observation
INVALID REPLY (reply has no JSON action). Answer again: one JSON action line first.

## step 30 (0.0s)
### action
{"tool": "done"}
### observation
(agent finished)


# REPLY

{"families": [{"name": "malformed_tool_call_format", "share": 0.4, "cause": "The agent drifts out of the required JSON action format (raw fences, `cmd:cat`, mixed `write`/`bash` keys, bare prose), gets INVALID REPLY or empty observations, then flails in a loop retrying trivially different syntax until steps or time run out.", "evidence": ["query-optimize: \"bash: line 1: cmd:cat: command not found\"", "query-optimize: \"bash: line 1: /arg_key: No such file or directory\"", "query-optimize: step 51–58 repeated `ls /app > /app/out.txt` variants with exit 0 but no visible output until `limited`", "git-multibranch: \"{\"tool\": \"bash\", \"write\", \"path\": \"/etc/ssh/sshd_config.d/00-fix.conf\"}\" -> INVALID REPLY", "db-wal-recovery: \"INVALID REPLY (reply has no JSON action). Answer again: one JSON action line first.\"", "model-extraction-relu-logits: \"ERROR: write takes exactly one fenced block with the complete content\"", "password-recovery: \"\n\u8f34\u0014write finish\u8f34\u0015write\" (step 25)"]}, {"name": "empty_observation_panic_loop", "share": 0.2, "cause": "When a command exits 0 but the observation shows no content, the agent concludes output is being swallowed and burns dozens of steps on redirection/tee/awk workarounds instead of continuing the actual task.", "evidence": ["query-optimize: steps 45\u201358 alternate `cat`, `> /app/q.txt`, `tee /tmp/l2.txt`, `wc -c`, `awk '{print}'` all with `[exit 0]` and no output"]}, {"name": "unverified_premature_done", "share": 0.15, "cause": "The agent declares 'all requirements verified' from its own ad-hoc checks and calls done without re-reading the task spec or testing from a clean state (fresh clone, default user, exact test flow), so grader-side requirements are silently missed.", "evidence": ["git-multibranch: \"All requirements verified: SSH git server with password auth...\" then `done` — but task graded FAIL; earlier \"Permission denied, please try again.\" on plain `git push` shows the exact grader-style push path was never made to work without sshpass", "git-multibranch: notes were written only after `rm -rf /tmp/t`, deleting the evidence that plain push once failed"]}, {"name": "timeout_from_overengineered_method", "share": 0.15, "cause": "The agent builds an elaborate, iteratively-debugged algorithm (sampling, bisection, clustering) instead of a first-cut solution that already satisfies the acceptance test, running the clock out mid-rewrite.", "evidence": ["model-extraction-relu-logits: 48 steps, 2090s, ended `timeout` with step 48 still writing a rewritten steal.py: \"The bug is clear: `p` is a grid point (error ~1e-3)... I'll refine the kink by bisection first.\""]}, {"name": "read_requirements_only_once", "share": 0.1, "cause": "Requirements read at step 1 are not re-checked before finishing; details like exact file locations or which side must push get dropped when the plan evolves.", "evidence": ["git-multibranch: wrote notes to `/agent/NOTES.md` and tried `cat > /git/project.git/NOTES.md` (empty), spec-derived outputs not confirmed"]}]}