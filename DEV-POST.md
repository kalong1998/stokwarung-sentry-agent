---
title: "My warung restock agent burned 33k tokens and ordered nothing — Sentry Agent Tracing showed me why"
published: false
tags: sentrychallenge, ai, python, agents
---

<!-- DRAFT — do not publish until real Sentry screenshots are inserted
     (see DEMO.md). Deadline: Dec 27, 2026 11:59 PM PST.
     Template sections per https://dev.to/challenges/sentry-2026-12-02 -->

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02)*

## What I Built

**StokWarung**, an AI agent for an Indonesian *warung* (micro-shop). It
reads 14 days of sales and current stock, decides what to reorder for the
next 3 days, prices it against the supplier catalog, and drafts a
WhatsApp order message to the supplier.

The first version ran without crashing — exit code 0, no exception in the
logs — and produced an order worth **Rp0**. Empty. While burning
**33,266 tokens** to do it. Nothing in my print statements explained
that. The Sentry traces did, in about a minute.

Repo: https://github.com/kalong1998/stokwarung-sentry-agent
Run it yourself, no keys needed: `python3 -m stokwarung --mode compare`

Full disclosure on the model: so anyone can reproduce this with zero API
keys, the default model is a deterministic local planner. What is *not*
simulated: the tool calls against real CSV/JSON data, the token
accounting (estimated from the actual prompt text at ~4 chars/token, so
stuffing a raw ledger into a prompt really does cost more), the latency,
and every Sentry span. Point `LLM_API_KEY` at any OpenAI-compatible
endpoint and real usage numbers are recorded instead.

## How I Traced My Agent with Sentry

A hand-rolled loop gets no auto-instrumentation, so I used Sentry's
manual Agent Tracing with the Python SDK (3.1.0). Setup is one env var —
the DSN never touches the code:

```python
sentry_sdk.init(dsn=os.environ["SENTRY_DSN"], traces_sample_rate=1.0,
                environment="challenge-demo")
```

Every run is one span tree. Model calls and tool calls are **siblings**
under the agent root, so model latency never includes tool time:

```text
invoke_agent StokWarung Restock Agent   gen_ai.invoke_agent
├── execute_tool check_stock            gen_ai.execute_tool
├── execute_tool read_ledger            gen_ai.execute_tool   (×12 in v1!)
├── chat local-planner-sim              gen_ai.chat           (×12 in v1!)
├── execute_tool supplier_price         gen_ai.execute_tool   ERROR KeyError (×36!)
└── execute_tool draft_order            gen_ai.execute_tool
```

- **Agent run** — `gen_ai.invoke_agent` root with `gen_ai.agent.name`,
  a per-run `gen_ai.conversation.id` (`stokwarung-v1-…` / `stokwarung-v2-…`)
  so before/after runs sit side by side in Conversations, and the run's
  total token usage.
- **Model calls** — `gen_ai.chat` with `gen_ai.request.model` and
  `gen_ai.usage.input_tokens` / `output_tokens` / `total_tokens`.
- **Tool calls** — `gen_ai.execute_tool` with `gen_ai.tool.name`,
  `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result`; a failed call
  sets span status `error` and records `error.type`.

<!-- SCREENSHOT 1: Sentry Agents/Conversations list showing stokwarung-v1
     and stokwarung-v2 conversations with token totals -->

## What the Traces Showed

### 1. 36 broken tool calls, all the same KeyError

The waterfall was a wall of red `execute_tool supplier_price` spans —
three identical failures per item. Clicking one showed the arguments:
`{"item": "Minyak Goreng 1L"}`. My supplier catalog is keyed by slug
(`minyak_goreng_1l`); the agent was passing the display name, getting a
`KeyError`, and my retry loop faithfully retried the *exact same broken
call* three times. No price ever came back, so no order line was ever
added — that's the Rp0 order. The agent hadn't crashed; it had silently
given up 36 times.

<!-- SCREENSHOT 2: v1 waterfall with red supplier_price spans +
     one span open showing arguments and error.type=KeyError -->

### 2. 33k input tokens to restock a 12-item shop

The `gen_ai.chat` spans each carried ~2,750 input tokens, twelve times.
Why? For every low-stock item, v1 re-read the **full raw 14-day ledger**
(168 rows) and stuffed it into the prompt. The trace made the pattern
obvious: `read_ledger` → `chat` → `read_ledger` → `chat`, twelve times,
when one compact per-item average is all the decision needs.

<!-- SCREENSHOT 3: v1 chat span detail with input_tokens, or Agent
     Activity token breakdown -->

### The fix

- `slugify(item)` before price lookup; cache prices; **never retry an
  identical failing call**.
- One `ledger_summary` tool (avg daily sales per item), one planning call.

| metric | v1 | v2 |
|---|---|---|
| total tokens | 33,266 | **161** (−99.5%) |
| model calls | 12 | 1 |
| tool calls | 50 | 15 |
| tool errors | 36 | 0 |
| order produced | Rp0 (empty) | Rp1,568,300, 12 lines |

<!-- SCREENSHOT 4: v2 waterfall, clean, single chat span -->

## Bonus: Broken Tool Calls + Wasted Tokens

Both bonus hunts in one agent: the traces surfaced **broken tool calls**
(36 identical `KeyError`s that logs had swallowed) and **wasted tokens**
(99.5% of the spend was re-sending a ledger the agent had already read).
Using a distinct `gen_ai.conversation.id` per version turned Sentry's
Conversations view into a before/after diff — same task, same data, the
only difference is what the traces taught me to fix.

## Demo

<!-- DEMO: video link or working link required by the rules.
     Plan: 60-90s screen recording per DEMO.md, or repo + run command. -->

- Code: https://github.com/kalong1998/stokwarung-sentry-agent
- Reproduce: `python3 -m stokwarung --mode compare` (no keys; add
  `SENTRY_DSN` to see your own traces in Sentry)
