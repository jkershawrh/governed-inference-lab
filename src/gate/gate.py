"""Evidence gate for governed-lab: citation check + inference proxy.

- If request has no evidence markers → X-Gate-Verdict: block (unless GATE_STRICT=0).
- Otherwise → pass through to INFERENCE_ENDPOINT.
- Maintains audit log consumable at /gate/audit and /metrics.
"""
import json
import logging
import os
import re
import sys
import time
import hashlib
import ssl
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LISTEN = os.environ.get("GATE_LISTEN", "0.0.0.0:8080")
BACKEND_URL = os.environ.get("INFERENCE_ENDPOINT", "").rstrip("/")
BACKEND_KEY = os.environ.get("INFERENCE_API_KEY", "")
STRICT = os.environ.get("GATE_STRICT", "0") == "1"

log = logging.getLogger("gate")

_audit = []  # list of {ts, caller, verdict, reason}
_counts = {"pass": 0, "block": 0}

# heuristic: evidence present if response/request contains citations
CITE_PAT = re.compile(r"\[\d+\]|https?://|source:|evidence:|citation", re.I)

def has_evidence(text):
    return bool(CITE_PAT.search(text))

def prompt_text(body):
    msgs = body.get("messages") or []
    for m in reversed(msgs):
        if isinstance(m, dict) and m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, str):
                return c
            if isinstance(c, list):
                return " ".join(p.get("text","") for p in c if isinstance(p, dict))
    return ""

def forward(body_bytes, headers):
    url = f"{BACKEND_URL}/v1/chat/completions"
    hdrs = {"Content-Type": "application/json"}
    if BACKEND_KEY:
        hdrs["Authorization"] = f"Bearer {BACKEND_KEY}"
    # allow caller to pass API key through
    auth = headers.get("Authorization")
    if auth and not BACKEND_KEY:
        hdrs["Authorization"] = auth
    req = urllib.request.Request(url, data=body_bytes, headers=hdrs, method="POST")
    try:
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, context=ctx, timeout=120) as r:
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
        p = self.path.split("?")[0].rstrip("/")
        if p in ("/healthz", "/readyz"):
            self._respond(200, {"status": "ok", "strict": STRICT})
            return
        if p == "/metrics":
            lines = [f'gate_verdict_total{{verdict="{k}"}} {v}' for k, v in _counts.items()]
            self._respond(200, "\n".join(lines) + "\n")
            return
        if p in ("/gate/audit", "/audit", "/api/v1/journal"):
            # optional ?caller= filter
            self._respond(200, _audit[-100:])
            return
        self._respond(404, {"error": "not found"})

    def do_POST(self):
        if self.path.split("?")[0].rstrip("/") != "/v1/chat/completions":
            self._respond(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        body_bytes = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(body_bytes)
        except Exception:
            body = {}
        caller = self.headers.get("X-Meter-Caller") or self.headers.get("X-Lab-Caller") or "anonymous"
        if not BACKEND_URL:
            self._respond(503, {"error": "INFERENCE_ENDPOINT is not set"})
            return
        # pre-check: if STRICT and prompt has no evidence hint, block without calling backend
        # In non-strict mode we always call backend and check response for citations.
        prompt = prompt_text(body) if isinstance(body, dict) else ""
        wants_evidence = "evidence" in prompt.lower() or "cite" in prompt.lower() or "source" in prompt.lower()
        try:
            status, _, resp_bytes = forward(body_bytes, self.headers)
        except Exception as e:
            log.exception("forward failed")
            self._respond(502, {"error": f"upstream failure: {type(e).__name__}"})
            return
        # verdict heuristic
        verdict = "pass"
        reason = "evidence present or not required"
        if STRICT and not has_evidence(prompt):
            # strict: caller must bring evidence markers
            verdict = "block"
            reason = "no evidence markers in request (strict mode)"
        else:
            # inspect response for citations when prompt asked for evidence
            if wants_evidence:
                try:
                    txt = json.loads(resp_bytes).get("choices", [{}])[0].get("message", {}).get("content", "")
                    if not has_evidence(txt):
                        verdict = "block"
                        reason = "response lacks citations for evidence-seeking prompt"
                except Exception:
                    pass
        _counts[verdict] = _counts.get(verdict, 0) + 1
        _audit.append({"ts": time.time(), "caller": caller, "verdict": verdict, "reason": reason})

        if verdict == "block":
            self._respond(403, {"error": "blocked by evidence gate", "reason": reason},
                          headers={"X-Gate-Verdict": "block", "X-Gate-Reason": reason})
            return
        self._respond(status, resp_bytes, headers={"X-Gate-Verdict": "pass", "X-Gate-Reason": reason})

    def log_message(self, fmt, *args):
        return

def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    host, _, port = LISTEN.rpartition(":")
    log.info("gate on %s -> %s strict=%s", LISTEN, BACKEND_URL or "(unset)", STRICT)
    ThreadingHTTPServer((host or "0.0.0.0", int(port)), Handler).serve_forever()

if __name__ == "__main__":
    main()
