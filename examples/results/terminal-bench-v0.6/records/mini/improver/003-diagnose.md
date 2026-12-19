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
## terminal-bench/password-recovery — val — FAIL — 20 steps, 196.7s
# Trajectory — 20 steps, ended `done`

## step 1 (0.3s)
### action
{"tool": "bash", "cmd": "ls -la /app; mount | head -30; df -h"}
### observation
[exit 0]
total 12
drwxr-xr-x 1 root root 4096 Oct 22  2025 .
drwxr-xr-x 1 root root 4096 Dec 18 21:47 ..
drwxr-xr-x 8 root root 4096 Oct 22  2025 varsea
overlay on / type overlay (rw,relatime,lowerdir=/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/2102/fs:/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/837/fs:/var/lib/desktop-containerd/daemon/io.containerd.snapshotter.v1.overl
…(omitted 13848 chars)…
g `"'

## step 14 (0.3s)
### action
{"tool": "bash", "cmd": "f=/app/varsea/disks/sub1/subA/subAlpha/ae3f4c.dat; od -A d -c -j 259920 -N 40 $f; od -A d -c -j 3145730 -N 30 $f; python3 -c \"
d=open('$f','rb').read()
import re
for m in re.finditer(rb'[A-Z0-9]{20,}', d):
    s=m.group().decode()
    print(m.start(), len(s), s)
\" | head -20"}
### observation
[exit 0]
0259920 241   n 310 336   1   ! 234 177 320   H 202 364  \n 262 207 346
0259936 252   E   W   5   4   ~ 005   M 273 250   N 026 266   9   >   8
0259952   Y 201 364 267   b 233   r 311
0259960
3145730   V   B   3   B   V   4   W   W   5   4  \n   P   K 001 002 036
3145746 003  \n  \0  \0  \0  \0  \0   S   %   V   [ 304   ]   r
3145760
bash: line 1: python3: command not found

## step 15 (0.4s)
### action
{"tool": "bash", "cmd": "which python perl awk; perl -ne 'while(/([A-Z0-9]{20,})/g){print pos()-length($1),\" \",length($1),\" $1\\n\"}' /app/varsea/disks/sub1/subA/subAlpha/ae3f4c.dat | head"}
### observation
[exit 0]
/usr/bin/perl
/usr/bin/awk

## step 16 (0.3s)
### action
{"tool": "bash", "cmd": "perl -e 'open F,\"<\",\"/app/varsea/disks/sub1/subA/subAlpha/ae3f4c.dat\"; local $/; $d=<F>; while($d =~ /([A-Z0-9]{20,})/g){ my $p=pos($d); print $p-length($1),\" \",length($1),\" \",$1,\"\\n\"; }'"}
### observation
[exit 0]

## step 17 (1.3s)
### action
{"tool": "bash", "cmd": "perl -e 'use Compress::Raw::Zlib; open F,\"<\",\"/app/varsea/disks/sub1/subA/subAlpha/ae3f4c.dat\"; local $/; $d=<F>; $s=\"PASSWORD=8XDP5Q2RT9ZK7VB3BV4WW54\n\"; printf \"%d %d\\n\", length($s), Compress::Raw::Zlib::crc32($s); ' ; printf 'PASSWORD=8XDP5Q2RT9ZK7VB3BV4WW54' > /tmp/g; od -A d -c /app/varsea/disks/sub1/subA/subAlpha/ae3f4c.dat | sed -n '1p' >/dev/null"}
### observation
[exit 0]
33 2960285124

## step 18 (0.3s)
### action
{"tool": "bash", "cmd": "od -A d -c -j 1048610 -N 60 /app/varsea/disks/sub1/subA/subAlpha/ae3f4c.dat; od -A d -c -j 4150390 -N 10 /app/varsea/disks/sub1/subA/subAlpha/ae3f4c.dat; od -A d -c -j 3145722 -N 30 /app/varsea/disks/sub1/subA/subAlpha/ae3f4c.dat"}
### observation
[exit 0]
1048610   l   a   u   n   c   h   c   o   d   e   .   t   x   t   U   T
1048626  \t  \0 003 275   ` 370   h 275   ` 370   h   u   x  \v  \0 001
1048642 004  \0  \0  \0  \0 004  \0  \0  \0  \0   P   A   S   S   W   O
1048658   R   D   =   8   X   D   P   5   Q   2   R   T
1048670
4150390   8   X   D   ] 377 265 357   &  \a   z
4150400
3145722   i  \n   i 260 244   \   K   7   V   B   3   B   V   4   W   W
3145738   5   4  \n   P   K 001 002 036 003  \n  \0  \0  \0  \0
3145752

## step 19 (0.3s)
### action
{"tool": "bash", "cmd": "printf 'PASSWORD=8XDP5Q2RT9ZK7VB3BV4WW54\n' > /app/recovered_passwords.txt; cat /app/recovered_passwords.txt; grep -c . /app/recovered_passwords.txt"}
### observation
[exit 0]
PASSWORD=8XDP5Q2RT9ZK7VB3BV4WW54
1

## step 20 (0.0s)
### action
{"tool": "done"}
### observation
(agent finished)


## terminal-bench/sparql-university — train — PASS — 12 steps, 188.5s
# Trajectory — 12 steps, ended `done`

## step 1 (0.2s)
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
…(omitted 16238 chars)…
te <= "2025-08-16"^^xsd:date)
        FILTER NOT EXISTS {
          ?student uni:hasGraduationDate ?gradDate .
          FILTER (?gradDate < "2025-08-16"^^xsd:date)
        }
      }
      GROUP BY ?bigDept
    }
    FILTER (?enrolledCount > 10)
  }

  # Countries where the professor currently works
  ?dept uni:belongsTo ?university .
  ?university uni:locatedInCountry ?country .
}
GROUP BY ?professorName
ORDER BY ?professorName

## step 12 (0.0s)
### action
The query is saved. Expected results based on my manual data analysis: Orfeas Menis (GR, US), Pepe Attanasio (PT, GR), and Aristotle Tympas (GR) — ComputerScience_NTUA (12 current students) and HistoryAndPhilosophy_NKUA (13 current students) are the only departments with >10 currently enrolled students; Marie Dubois is excluded since Mathematics_Sorbonne has only 6 current students.

{"tool": "done"}
### observation
(agent finished)


## terminal-bench/regex-log — train — PASS — 9 steps, 213.0s
# Trajectory — 9 steps, ended `done`

## step 1 (0.0s)
### action
I'll write the regex and then verify with a test script.<tool_call>write<arg_key>path</arg_key> "/app/regex.txt"
### observation
ERROR: write takes exactly one fenced block with the complete content

## step 2 (0.0s)
### action
{"tool":"write","path":"/app/regex.txt"}
```
(?m)^(?=[^\n]*\b(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)(?:\.(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)){3}\b)(?:.*?(?<![\w])(?:(?:\d{4})-(?:(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])|(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01]))|... )... 
```
Hmm, let me simplify. Cleaner: us
…(omitted 4024 chars)…
r 1134-12-1234 and 1.2.3.4' '2020-01-01 1.2.3.4 2021-02-29 end' '2022-12-31 192.168.1.100' '2023-02-30 1.2.3.4' 'x2024-03-05 1.2.3.4' '2024-03-05 1.2.3.4x' '2024-03-05 1.2.3.4 2024-13-01' '2024-03-05 1.2.3.4 06-06-06' '2024-04-31 8.8.8.8' | grep -P -o -f /app/regex.txt | grep -P '\\d{4}-\\d\\d-\\d\\d$'; echo rc=$?"}
### observation
[exit 0]
2023-05-12
2020-01-01 1.2.3.4 2021-02-29
2022-12-31
2024-03-05
2024-03-05
rc=0

## step 9 (0.0s)
### action
All test cases pass:

- Valid dates with IPv4 → matched (2023-05-12, 2022-12-31, 192.168.1.100 line)
- Line without IPv4 → no match
- `1134-12-1234` (fake date) → no match
- Multiple dates → only the last one (2021-02-29)
- Invalid dates (2023-02-30, 2024-13-01, 2024-04-31) → no match
- Date immediately adjacent to alphanumerics (x2024-03-05, 2024-03-05x) → no match
- Feb 29 allowed in all years

{"tool":"done"}
### observation
(agent finished)


## terminal-bench/git-multibranch — val — PASS — 46 steps, 450.0s
# Trajectory — 46 steps, ended `done`

## step 1 (0.3s)
### action
{"tool": "bash", "cmd": "ls /agent/harness; cat /etc/os-release | head -3; which git nginx sshd openssl 2>&1; id"}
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
/usr/bin/git
/usr/sbin/nginx
/usr/sbin/sshd
/usr/bin/openssl
uid=0(root) gid=0(root) groups=0(root)

## step 2 (0.4s)
### action
{"tool": "bash", "cmd": "id git 2>&1; ls /git 2>&1; ls /etc/nginx/sites-enabled/ 2>&1; grep -E 'PasswordAuthentication|U
…(omitted 32138 chars)…
.crt).\n- Site config: /etc/nginx/sites-enabled/default — root /var/www/html, /dev/ aliased to /var/www/html/dev/.\n- post-receive hook at /git/project/hooks/post-receive deploys `main` to /var/www/html (excluding any dev/ dir) and `dev` to /var/www/html/dev on each push. Synchronous, completes in ~1.3s (within the 3s requirement).\n\nVerified end-to-end: clone over SSH, create main and dev branches with the required index.html contents, push both, then curl -k https://localhost:8443/index.html and /dev/index.html returned the expected content. Repo was reset to empty afterwards so the tester starts from a fresh clone. Test helper scripts left in /tmp (sshpass.py, full-test.sh).\n\nAssumption: repo path is /git/project exactly as the test URL git@localhost:/git/project specifies.\n"}
### observation
[exit 0]

## step 46 (0.0s)
### action
{"tool": "done"}
### observation
(agent finished)


# REPLY

{"families": [{"name": "guessed_completion_without_verification", "share": 0.6, "cause": "The agent reconstructs a fragmented answer by guessing the unreadable middle segment and submits it without proving the guess — it inserted '9Z' into the password string with no check (e.g. CRC it computed was never compared against anything), so an unverifiable guess became the final output.", "evidence": ["password-recovery: step 17: 'printf \"%d %d\\n\", length($s), Compress::Raw::Zlib::crc32($s);' (computed a checksum but never validated it against the disk's stored checksum)", "password-recovery: step 19: 'printf 'PASSWORD=8XDP5Q2RT9ZK7VB3BV4WW54\\n' > /app/recovered_passwords.txt' (contains the guessed '9Z' segment never directly read from disk)"]}, {"name": "unverified_single_answer_vs_multi_instance_task", "share": 0.3, "cause": "The agent stops at the first recovered value and writes one line, without re-reading the task statement to check whether the output should contain one password per disk/subdirectory; it declared done after a single grep -c 1 self-check.", "evidence": ["password-recovery: step 19: 'cat /app/recovered_passwords.txt; grep -c . /app/recovered_passwords.txt' — '1' (self-check counts only lines, not against task requirements)"]}, {"name": "missing_tool_fallback_cost", "share": 0.1, "cause": "The agent writes python3 one-liners without first confirming the interpreter exists, burning steps and switching to mid-stream rewrites when the environment lacks the tool.", "evidence": ["password-recovery: step 14: 'bash: line 1: python3: command not found'"]}]}