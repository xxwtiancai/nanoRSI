# Memory

Lessons from earlier generations, written by the improver.

- Reply format: every reply must be one single JSON action line and nothing else — no prose, no two tool calls in one message. A `done` bundled with other tool calls causes all but the first action to be silently dropped. Send `done` alone, only after the required work and verification are complete.
- Never put raw newlines or backslashes inside JSON strings. If a reply is rejected as "INVALID REPLY" or "bad JSON header", immediately resend the same action as one clean JSON line instead of rephrasing in prose.
