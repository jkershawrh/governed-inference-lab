"""Meter proxy — copied from token-cost-accounting-quickstart with BACKEND_URL → gate."""
import hashlib
import json
import logging
import os
import sys
import time
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import yaml

LISTEN = os.environ.get("METER_LISTEN", "0.0.0.0:8080")
BACKEND_URL = os.environ.get("METER_BACKEND_URL", os.environ.get("GATE_URL", "http://governed-lab-gate:8080")).rstrip("/")
BACKEND_KEY = os.environ.get("METER_BACKEND_API_KEY", "")
CONFIG_PATH = os.environ.get("METER_CONFIG", "/etc/token-cost/pricing.yaml")
LEDGER_PATH = os.environ.get("METER_LEDGER", "")
PATH_MODE = os.environ.get("METER_PATH_MODE", "") == "gateway"

log = logging.getLogger("token-cost")
_spend = {}
_ledger = []

def caller_id(headers):
    auth = headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return "key:" + hashlib.sha256(auth[7:].encode()).hexdigest()[:12]
    named = headers.get("X-Meter-Caller", "") or headers.get("X-Lab-Caller", "")
    return named or "anonymous"

def load_config(path=None):
    with open(path or CONFIG_PATH, encoding="utf-8") as h:
        return yaml.safe_load(h)

CONFIG = {}
BUDGETS = {}
MODE = "monitor"

def price_of(model, pt, ct):
    entry = CONFIG.get("models", {}).get(model) or CONFIG.get("models", {}).get("default")
    if not entry:
        return 0.0, True
    cost = (pt * entry.get("prompt_per_1k", 0) + ct * entry.get("completion_per_1k", 0)) / 1000.0
    return round(cost, 6), False

def record(caller, model, pt, ct, unmetered):
    cost, unknown = price_of(model, pt, ct)
    unmetered = unmetered or unknown
    entry = {"ts": time.time(), "caller": caller, "model": model, "prompt_tokens": pt, "completion_tokens": ct, "cost": cost if not unmetered else 0.0, "unmetered": unmetered}
    _ledger.append(entry)
    if LEDGER_PATH:
        with open(LEDGER_PATH, "a", encoding="utf-8") as h:
            h.write(json.dumps(entry) + "\n")
    state = _spend.setdefault(caller, {"cost": 0.0, "tokens": 0, "requests": 0, "by_model": {}})
    state["requests"] += 1
    if not unmetered:
        state["cost"] = round(state["cost"] + cost, 6)
        state["tokens"] += pt + ct
        pm = state["by_model"].setdefault(model, {"cost": 0.0, "requests": 0})
        pm["cost"] = round(pm["cost"] + cost, 6)
        pm["requests"] += 1
    return cost, unmetered

def remaining_budget(caller):
    b = BUDGETS.get(caller)
    if b is None:
        return None
    return round(b - _spend.get(caller, {}).get("cost", 0.0), 6)

def usage_of(rb):
    try:
        u = json.loads(rb).get("usage") or {}
        return int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0), False
    except Exception:
        return 0, 0, True

def forward(body_bytes, headers, model=None):
    url = f"{BACKEND_URL}/ai-models/{model}/v1/chat/completions" if (PATH_MODE and model) else f"{BACKEND_URL}/v1/chat/completions"
    hdrs = {"Content-Type": "application/json"}
    if BACKEND_KEY:
        hdrs["Authorization"] = f"Bearer {BACKEND_KEY}"
    for k in ("X-Meter-Caller", "X-Lab-Caller", "X-Gate-Check", "X-Router-Label"):
        v = headers.get(k)
        if v:
            hdrs[k] = v
    req = urllib.request.Request(url, data=body_bytes, headers=hdrs, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def _respond(self, status, payload, headers=None):
        if isinstance(payload, (dict, list)):
            payload = json.dumps(payload).encode()
            ctype = "application/json"
        elif isinstance(payload, str):
            payload = payload.encode()
            ctype = "text/plain; version=0.0.4"
        else:
            ctype = "application/json"
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/")
        # strip query for routing; keep original for downstream proxy
        if path in ("/healthz", "/readyz"):
            self._respond(200, {"status": "ok", "mode": MODE, "models": sorted(CONFIG.get("models", {}))})
            return
        if path == "/metrics":
            lines = []
            for caller, state in sorted(_spend.items()):
                lines.append(f'token_cost_spend_dollars{{caller="{caller}"}} {state["cost"]}')
                lines.append(f'token_cost_tokens_total{{caller="{caller}"}} {state["tokens"]}')
                lines.append(f'token_cost_requests_total{{caller="{caller}"}} {state["requests"]}')
                for model, per in state["by_model"].items():
                    lines.append(f'token_cost_model_spend_dollars{{caller="{caller}",model="{model}"}} {per["cost"]}')
            self._respond(200, "\n".join(lines) + "\n" if lines else "")
            return
        if path.startswith("/spend/"):
            caller = path.rsplit("/", 1)[-1]
            state = _spend.get(caller)
            if state is None:
                self._respond(404, {"error": "unknown caller"})
                return
            self._respond(200, {"caller": caller, **state, "remaining_budget": remaining_budget(caller)})
            return
        if path.startswith("/gate/") or path.startswith("/api/v1/"):
            # proxy to gate
            url = f"{BACKEND_URL}{self.path}"
            try:
                with urllib.request.urlopen(url, timeout=10) as r:
                    self._respond(r.status, r.read())
                    return
            except Exception:
                pass
            self._respond(404, {"error": "not found"})
            return
        self._respond(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0].rstrip("/") != "/v1/chat/completions":
            self._respond(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        body_bytes = self.rfile.read(length) if length else b"{}"
        caller = caller_id(self.headers)
        remaining = remaining_budget(caller)
        if MODE == "guard" and remaining is not None and remaining <= 0:
            self._respond(429, {"error": "budget exhausted", "caller": caller, "remaining_budget": remaining})
            return
        if not BACKEND_URL:
            self._respond(503, {"error": "METER_BACKEND_URL is not set"})
            return
        model = ""
        try:
            model = json.loads(body_bytes).get("model", "") or ""
        except Exception:
            pass
        try:
            status, rheaders, response = forward(body_bytes, self.headers, model)
        except Exception as e:
            log.exception("forward failed")
            self._respond(502, {"error": f"upstream failure: {type(e).__name__}"})
            return
        pt, ct, unmetered = usage_of(response)
        try:
            model = json.loads(response).get("model", "") or model
        except Exception:
            unmetered = True
        cost, unmetered = record(caller, model, pt, ct, unmetered)
        headers = {"X-Meter-Cost": f"{cost:.6f}", "X-Meter-Tokens": str(pt + ct)}
        # propagate gate verdict headers
        for k in ("X-Gate-Verdict", "X-Gate-Reason"):
            v = rheaders.get(k) or rheaders.get(k.lower())
            if v:
                headers[k] = v
        remaining = remaining_budget(caller)
        if remaining is not None:
            headers["X-Meter-Remaining"] = f"{remaining:.6f}"
            if remaining <= CONFIG.get("warn_at_remaining", 1.0):
                headers["X-Spend-Warning"] = "true"
        log.info("metered caller=%s model=%s cost=%.6f unmetered=%s", caller, model, cost, unmetered)
        self._respond(status, response, headers=headers)

    def log_message(self, fmt, *args):
        return

def main():
    global CONFIG, BUDGETS, MODE
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    CONFIG = load_config()
    BUDGETS = {b["caller"]: float(b["budget"]) for b in CONFIG.get("budgets", [])}
    MODE = CONFIG.get("mode", "monitor")
    host, _, port = LISTEN.rpartition(":")
    log.info("meter on %s, mode=%s, backend=%s", LISTEN, MODE, BACKEND_URL or "(unset)")
    from http.server import ThreadingHTTPServer
    ThreadingHTTPServer((host or "0.0.0.0", int(port)), Handler).serve_forever()

if __name__ == "__main__":
    main()
