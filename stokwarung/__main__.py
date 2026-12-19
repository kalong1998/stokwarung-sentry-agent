import argparse, json
from . import agent, tracing


def show(mode):
    r = agent.run(mode)
    print(f"\n=== mode {mode}  conversation={r['conversation_id']}  "
          f"tracing={r['tracing_backend']} ===")
    tracing.print_tree()
    print(f"model_calls={r['model_calls']} tool_calls={r['tool_calls']} "
          f"tool_errors={r['tool_errors']} tokens={r['total_tokens']} "
          f"(in {r['input_tokens']} / out {r['output_tokens']})")
    print(r["order_text"])
    tracing.dump(f"trace-{mode}.json")
    print(f"span record written to trace-{mode}.json")
    return r


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="StokWarung restock agent")
    ap.add_argument("--mode", choices=["v1", "v2", "compare"], default="compare")
    args = ap.parse_args()
    if args.mode == "compare":
        a, b = show("v1"), show("v2")
        print("\n=== v1 -> v2 ===")
        for k in ("model_calls", "tool_calls", "tool_errors", "total_tokens"):
            print(f"{k}: {a[k]} -> {b[k]}")
    else:
        show(args.mode)
