"""StokWarung restock agent.

Task: look at 14 days of warung (Indonesian micro-shop) sales + current
stock, decide what to reorder for the next 3 days, price it, and draft a
WhatsApp order to the supplier.

mode=v1  naive loop, as first written:
         - re-reads the FULL raw ledger and stuffs it into the model
           prompt once per low-stock item (token bloat)
         - calls supplier_price with the display name ("Minyak Goreng 1L")
           instead of the slug key, gets KeyError, retries the identical
           broken call 3x per item (broken tool calls)
mode=v2  fixed after reading the Sentry traces:
         - one compact ledger_summary, one planning call
         - slugify() before price lookup, price cache, no blind retries
"""
import json, uuid

from . import model, tools, tracing

AGENT_NAME = "StokWarung Restock Agent"
LEAD_DAYS = 3  # reorder enough for 3 days of sales


def _model_call(prompt, stats):
    with tracing.span(f"chat {model.MODEL_NAME}", "gen_ai.chat") as s:
        reply, in_tok, out_tok = model.chat(prompt)
        s.set_attribute("gen_ai.request.model", model.MODEL_NAME)
        s.set_attribute("gen_ai.usage.input_tokens", in_tok)
        s.set_attribute("gen_ai.usage.output_tokens", out_tok)
        s.set_attribute("gen_ai.usage.total_tokens", in_tok + out_tok)
    stats["model_calls"] += 1
    stats["input_tokens"] += in_tok
    stats["output_tokens"] += out_tok
    return reply


def _tool_call(name, args, fn, stats):
    with tracing.span(f"execute_tool {name}", "gen_ai.execute_tool") as s:
        s.set_attribute("gen_ai.tool.name", name)
        s.set_attribute("gen_ai.tool.call.arguments", json.dumps(args))
        try:
            result = fn()
        except Exception as e:
            s.set_error(type(e).__name__)
            s.set_attribute("gen_ai.tool.call.result", f"ERROR: {e}")
            stats["tool_calls"] += 1
            stats["tool_errors"] += 1
            raise
        s.set_attribute("gen_ai.tool.call.result", str(result)[:200])
    stats["tool_calls"] += 1
    return result


def _low_stock_items(summary, stock):
    return [(item, avg, stock[item]) for item, avg in summary.items()
            if stock[item] < avg * LEAD_DAYS]


def run(mode="v2"):
    assert mode in ("v1", "v2")
    tracing.reset()
    conversation_id = f"stokwarung-{mode}-{uuid.uuid4().hex[:8]}"
    backend = tracing.init_tracing(conversation_id)
    stats = {"model_calls": 0, "tool_calls": 0, "tool_errors": 0,
             "input_tokens": 0, "output_tokens": 0}
    order_lines = []

    with tracing.span(f"invoke_agent {AGENT_NAME}", "gen_ai.invoke_agent") as root:
        root.set_attribute("gen_ai.agent.name", AGENT_NAME)
        root.set_attribute("gen_ai.conversation.id", conversation_id)
        root.set_attribute("agent.mode", mode)

        stock = _tool_call("check_stock", {}, tools.check_stock, stats)
        summary = tools.ledger_summary()
        low = _low_stock_items(summary, stock)

        if mode == "v1":
            for item, avg, on_hand in low:
                # BUG 1: full raw ledger re-read + stuffed into every prompt
                rows = _tool_call("read_ledger", {}, tools.read_ledger, stats)
                prompt = (f"Decide reorder qty for {item} (avg {avg}/day, "
                          f"stock {on_hand}). Full sales ledger:\n"
                          + "\n".join(str(r) for r in rows))
                _model_call(prompt, stats)
                qty = max(1, round(avg * LEAD_DAYS) - on_hand)
                # BUG 2: display name instead of slug -> KeyError, blind retry x3
                price = None
                for _ in range(3):
                    try:
                        price = _tool_call("supplier_price", {"item": item},
                                           lambda: tools.supplier_price(item), stats)
                        break
                    except KeyError:
                        continue
                if price is not None:
                    order_lines.append((item, qty, price))
        else:
            compact = _tool_call("ledger_summary", {}, tools.ledger_summary, stats)
            prompt = (f"Plan a {LEAD_DAYS}-day restock. Avg daily sales: "
                      f"{json.dumps(compact)} Stock: {json.dumps(stock)}")
            _model_call(prompt, stats)
            cache = {}
            for item, avg, on_hand in low:
                qty = max(1, round(avg * LEAD_DAYS) - on_hand)
                key = tools.slugify(item)
                if key not in cache:
                    cache[key] = _tool_call(
                        "supplier_price", {"item": key},
                        lambda k=key: tools.supplier_price(k), stats)
                order_lines.append((item, qty, cache[key]))

        order_text = _tool_call("draft_order", {"lines": len(order_lines)},
                                lambda: tools.draft_order(order_lines), stats)
        root.set_attribute("gen_ai.usage.input_tokens", stats["input_tokens"])
        root.set_attribute("gen_ai.usage.output_tokens", stats["output_tokens"])
        root.set_attribute("gen_ai.usage.total_tokens",
                           stats["input_tokens"] + stats["output_tokens"])

    tracing.flush()
    stats["total_tokens"] = stats["input_tokens"] + stats["output_tokens"]
    stats["order_lines"] = order_lines
    stats["order_text"] = order_text
    stats["conversation_id"] = conversation_id
    stats["tracing_backend"] = backend
    stats["spans"] = tracing.records()
    return stats
