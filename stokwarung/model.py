"""Model layer. Default: deterministic local planner (disclosed simulation,
zero API keys) so anyone can reproduce the traces. Token counts are
estimated from the actual prompt text (~4 chars/token), so stuffing the
raw ledger into a prompt really does cost more in the trace.

Optional real model: set LLM_API_KEY (+ LLM_BASE_URL, LLM_MODEL) for any
OpenAI-compatible endpoint; real usage numbers are then recorded.
"""
import json, os, urllib.request

MODEL_NAME = os.environ.get("LLM_MODEL", "local-planner-sim")


def estimate_tokens(text):
    return max(1, len(text) // 4)


def chat(prompt):
    """Returns (reply_text, input_tokens, output_tokens)."""
    api_key = os.environ.get("LLM_API_KEY")
    if api_key:
        base = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
        req = urllib.request.Request(
            base.rstrip("/") + "/chat/completions",
            data=json.dumps({"model": MODEL_NAME,
                             "messages": [{"role": "user", "content": prompt}]}).encode(),
            headers={"Authorization": f"Bearer {api_key}",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read())
        usage = data.get("usage", {})
        return (data["choices"][0]["message"]["content"],
                usage.get("prompt_tokens", estimate_tokens(prompt)),
                usage.get("completion_tokens", 0))
    # Deterministic planner: echoes a short structured decision.
    reply = "PLAN: " + prompt.splitlines()[0][:80]
    return reply, estimate_tokens(prompt), estimate_tokens(reply)
