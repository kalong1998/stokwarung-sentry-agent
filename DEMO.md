# Demo / screenshot plan (rules require: Sentry traces + screenshots + demo)

Blocker first: free Sentry Developer account + project + DSN (see below).
Then, in order:

1. `export SENTRY_DSN=...` (never commit it)
2. `python3 -m stokwarung --mode v1` then `--mode v2`
3. In Sentry → Agents / Conversations, screenshot:
   - S1: conversation list, `stokwarung-v1-…` vs `stokwarung-v2-…` token totals
   - S2: v1 waterfall (red `supplier_price` spans) + one span detail
     showing `gen_ai.tool.call.arguments` and `error.type=KeyError`
   - S3: v1 `gen_ai.chat` span detail / Agent Activity token breakdown
   - S4: v2 waterfall, clean
4. Demo video 60–90s: terminal `--mode compare` → Sentry v1 waterfall →
   v2 waterfall → order text. Upload unlisted YouTube or attach per DEV.
5. Insert screenshots + demo link into DEV-POST.md, set published, tag
   #sentrychallenge. Deadline Dec 27, 2026 11:59 PM PST (Dec 28 ~14:59 WIB).

## Sentry account step (user)
sentry.io → sign up free (Developer plan includes Agent Tracing, 1 user,
no card per challenge FAQ) → create Python project → copy DSN → hand to
agent via secure route / set as env only. Do not paste DSN in public post.
