# StokWarung — restock agent traced with Sentry Agent Tracing

An AI agent for an Indonesian *warung* (micro-shop): it reads 14 days of
sales + current stock, decides a 3-day restock, prices it against the
supplier list, and drafts a WhatsApp order. Every run is traced with
**Sentry Agent Tracing** (`gen_ai.invoke_agent` / `gen_ai.chat` /
`gen_ai.execute_tool` spans, token usage, tool arguments/results, errors).

Entry for the [Sentry Agent Tracing Challenge on DEV](https://dev.to/challenges/sentry-2026-12-02).

## The bug the traces found

The first version (`--mode v1`) "ran fine" — exit code 0, no crash — but
produced an **empty order (Rp0)** while burning **33,266 tokens**:

1. **Broken tool calls:** it called `supplier_price("Minyak Goreng 1L")`
   with the display name, but the supplier catalog is keyed by slug
   (`minyak_goreng_1l`). Every call raised `KeyError`, and the loop
   retried the *identical* broken call 3× per item → **36 error spans**.
2. **Token bloat:** it re-read the full raw 14-day ledger and stuffed it
   into the model prompt once per low-stock item → 12 model calls,
   33,016 input tokens for a 12-item shop.

Fixed version (`--mode v2`): one compact `ledger_summary`, one planning
call, `slugify()` before lookup, price cache, no blind retries.

| metric | v1 (naive) | v2 (fixed) |
|---|---|---|
| total tokens | 33,266 | **161** (−99.5%) |
| model calls | 12 | 1 |
| tool calls | 50 | 15 |
| tool errors | 36 | 0 |
| order produced | Rp0 (empty) | Rp1,568,300, 12 lines |

## Run it (no keys needed)

```bash
python3 -m stokwarung --mode compare   # v1 vs v2, span tree + metrics
python3 -m unittest discover -s tests  # 10 tests
```

Without `SENTRY_DSN` the same span tree is recorded locally to
`trace-v1.json` / `trace-v2.json`. The default model is a deterministic
local planner (disclosed simulation) so the demo reproduces with zero API
keys; token counts are estimated from the actual prompt text (~4
chars/token), tool calls/latency/errors are real.

## Send traces to Sentry (free Developer plan)

```bash
pip install sentry-sdk
export SENTRY_DSN="https://…@….ingest.sentry.io/…"
python3 -m stokwarung --mode v1
python3 -m stokwarung --mode v2
```

Both runs appear in Sentry's Agents / Conversations views as
`stokwarung-v1-…` and `stokwarung-v2-…`, ready to diff: waterfall,
token usage per `gen_ai.chat` span, and the 36 `KeyError` tool spans.

## Optional real model

Any OpenAI-compatible endpoint; real `usage` numbers are recorded:

```bash
export LLM_API_KEY=… LLM_MODEL=… LLM_BASE_URL=https://api.openai.com/v1
```

## Layout

- `stokwarung/agent.py` — agent loop, v1/v2 modes
- `stokwarung/tracing.py` — Sentry Agent Tracing + local recorder fallback
- `stokwarung/tools.py` — ledger/stock/price/order tools
- `stokwarung/model.py` — local planner + optional real LLM
- `data/` — sample warung sales ledger, stock, supplier prices
- `DEV-POST.md` — challenge submission draft · `DEMO.md` — screenshot/video plan

MIT licensed.
