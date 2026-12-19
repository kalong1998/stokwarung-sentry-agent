"""Agent tracing: Sentry Agent Tracing when SENTRY_DSN is set, local span
recorder otherwise (same span tree, written to trace-<mode>.json).

Span conventions follow Sentry's GenAI manual instrumentation:
  gen_ai.invoke_agent  root, one per agent run
  gen_ai.chat          one per model call (token usage attributes)
  gen_ai.execute_tool  one per tool call (arguments / result / error.type)
Model and tool spans are siblings under the root.
"""
import json, os, time, uuid

try:
    import sentry_sdk
except ImportError:  # app must run with zero installs in mock mode
    sentry_sdk = None

_records = []
_stack = []
_conversation_id = None


def init_tracing(conversation_id):
    global _conversation_id
    _conversation_id = conversation_id
    dsn = os.environ.get("SENTRY_DSN") or None
    if dsn and sentry_sdk is not None:
        sentry_sdk.init(dsn=dsn, traces_sample_rate=1.0,
                        environment=os.environ.get("SENTRY_ENVIRONMENT", "challenge-demo"))
        return "sentry"
    return "local"


def flush():
    if sentry_sdk is not None and os.environ.get("SENTRY_DSN"):
        sentry_sdk.flush(timeout=10)


class Span:
    def __init__(self, name, op):
        self.name, self.op = name, op
        self.attributes = {}
        self.status = "ok"
        self._sentry_span = None
        self._start = None

    def set_attribute(self, key, value):
        self.attributes[key] = value
        if self._sentry_span is not None:
            self._sentry_span.set_attribute(key, value)

    def set_error(self, error_type):
        self.status = "error"
        self.set_attribute("error.type", error_type)
        if self._sentry_span is not None:
            self._sentry_span.status = "error"

    def __enter__(self):
        self._start = time.perf_counter()
        if sentry_sdk is not None and os.environ.get("SENTRY_DSN"):
            self._sentry_span = sentry_sdk.start_span(name=self.name).__enter__()
            self._sentry_span.set_attribute("sentry.op", self.op)
            if _conversation_id:
                self._sentry_span.set_attribute("gen_ai.conversation.id", _conversation_id)
        _stack.append(self)
        return self

    def __exit__(self, *exc):
        duration_ms = round((time.perf_counter() - self._start) * 1000, 2)
        _stack.pop()
        _records.append({
            "name": self.name, "op": self.op, "status": self.status,
            "duration_ms": duration_ms,
            "parent": _stack[-1].name if _stack else None,
            "conversation_id": _conversation_id,
            "attributes": self.attributes,
        })
        if self._sentry_span is not None:
            self._sentry_span.__exit__(*exc)
        return False


def span(name, op):
    return Span(name, op)


def records():
    return list(_records)


def reset():
    _records.clear(); _stack.clear()


def dump(path):
    with open(path, "w") as f:
        json.dump(_records, f, indent=2)
    return path


def print_tree():
    for r in _records:
        depth = 0 if r["parent"] is None else 1
        mark = "ERROR" if r["status"] == "error" else "ok"
        print(f"{'  ' * depth}{r['name']}  [{r['op']}]  {r['duration_ms']}ms  {mark}")
