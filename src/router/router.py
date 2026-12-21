"""Governed-lab router: structural labels + heuristic classifier → downstream Meter.

Single downstream: METER_URL (the meter forwards to gate → backend).
Labels emitted as X-Router-Label / X-Router-Model headers.
"""
import json
import logging
import os
import re
import sys
import time
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LISTEN = os.environ.get("ROUTER_LISTEN", "0.0.0.0:8080")
DOWNSTREAM = os.environ.get("METER_URL", os.environ.get("METER_BACKEND_URL", "http://governed-lab-meter:8080"))
INFERENCE_ENDPOINT = os.environ.get("INFERENCE_ENDPOINT", "")

log = logging.getLogger("router")

CODE_PATTERNS = (
    ("fenced block", re.compile(r"```")),
    ("declaration", re.compile(r"(?m)^\s*(?:async\s+)?(?:def|class|func|function)\s+[A-Za-z_]\w*\s*[(:]")),
    ("import", re.compile(r"(?m)^\s*(?:import|from|package|using|#include)\s+\S")),
    ("traceback", re.compile(r"Traceback \(most recent call last\)")),
    ("sql", re.compile(r"(?mi)^\s*SELECT\s+.+\bFROM\b")),
    ("code request", re.compile(
        r"(?i)\b(?:write|implement|refactor|debug|fix|optimi[sz]e|port|generate)\b"
        r"[^.\n]{0,60}?\b(?:function|class|method|module|script|program|regular expression|regex|sql|query|unit test|test suite|test case|handler|endpoint)\b"
    )),
)

REASONING_MARKERS = ("prove", "derive", "why does", "step by step", "justify", "reasoning", "induction", "contradiction")
COMPLEX_MARKERS = ("design", "architecture", "compare", "trade-off", "tradeoff", "evaluate", "migrate")


def prompt_text(body):
    msgs = body.get("messages")
    if isinstance(msgs, list):
        for m in reversed(msgs):
            if isinstance(m, dict) and m.get("role") == "user":
                c = m.get("content")
                if isinstance(c, str):
                    return c
                if isinstance(c, list):
                    return " ".join(p.get("text", "") for p in c if isinstance(p, dict) and isinstance(p.get("text"), str))
    for k in ("prompt", "input", "text"):
        v = body.get(k)
        if isinstance(v, str):
            return v
    return ""


def has_image(body):
    for m in body.get("messages") or []:
        if not isinstance(m, dict):
            continue
        c = m.get("content")
        if isinstance(c, list):
            for p in c:
                if isinstance(p, dict) and (p.get("type") in ("image_url", "input_image", "image") or "image_url" in p):
                    return True
    return False


def looks_like_code(text):
    for name, pat in CODE_PATTERNS:
        if pat.search(text):
            return name
    return None


def heuristic_label(text):
    low = text.lower()
    if any(x in low for x in REASONING_MARKERS):
        return "REASONING"
    if any(x in low for x in COMPLEX_MARKERS):
        return "COMPLEX"
    if len(low.split()) > 40 or "\n" in text:
        return "MEDIUM"
    return "SIMPLE"


def decide(body):
    text = prompt_text(body)
    if has_image(body):
        return "VISION", "image part present"
    if not text.strip():
        return "UNKNOWN", "no prompt text"
    code = looks_like_code(text)
    if code:
        return "CODE", code
    label = heuristic_label(text)
    # long prompt escalation only for SIMPLE/UNKNOWN
    tokens = len(text) // 4
    if label in ("SIMPLE", "UNKNOWN") and tokens >= 3500:
        return ("XLONG" if tokens >= 7000 else "LONG"), "prompt exceeds narrow-context tier"
    return label, "classifier"


def forward(body_bytes, headers, path):
    url = f"{DOWNSTREAM.rstrip('/')}{path}"
    hdrs = {"Content-Type": "application/json"}
    for k in ("X-Meter-Caller", "X-Lab-Caller", "Authorization"):
        v = headers.get(k)
        if v:
            hdrs[k] = v
    req = urllib.request.Request(url, data=body_bytes, headers=hdrs, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, dict(resp.headers), resp.read()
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
            self._respond(200, {"status": "ok"})
            return
        if p == "/metrics":
            self._respond(200, "# router metrics: see meter/gate for spend/audit\n")
            return
        # Proxy spend/audit/metrics from downstream for single-entry convenience
        if p.startswith("/spend") or p.startswith("/gate") or p == "/metrics":
            # forward as GET to downstream
            url = f"{DOWNSTREAM.rstrip('/')}{self.path}"
            try:
                with urllib.request.urlopen(url, timeout=10) as resp:
                    self._respond(resp.status, resp.read())
                    return
            except Exception:
                pass
            self._respond(404, {"error": "not found"})
            return
        self._respond(404, {"error": "not found"})

    def do_POST(self):
        if not self.path.startswith("/v1/"):
            self._respond(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        body_bytes = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(body_bytes)
        except Exception:
            body = {}
        label, rule = decide(body if isinstance(body, dict) else {})
        # inject model hint for observability (meter/gate ignore it)
        try:
            status, rheaders, resp_bytes = forward(body_bytes, self.headers, self.path)
        except Exception as e:
            log.exception("forward failed")
            self._respond(502, {"error": f"upstream failure: {type(e).__name__}"})
            return
        # merge downstream headers + router headers
        headers = {"X-Router-Label": label, "X-Router-Rule": rule}
        # propagate downstream meter/gate headers
        for k in ("X-Meter-Cost", "X-Meter-Tokens", "X-Meter-Remaining", "X-Spend-Warning",
                  "X-Gate-Verdict", "X-Gate-Reason"):
            v = rheaders.get(k) or rheaders.get(k.lower())
            if v:
                headers[k] = v
        log.info("routed label=%s rule=%s status=%s", label, rule, status)
        self._respond(status, resp_bytes, headers=headers)

    def log_message(self, fmt, *args):
        return


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stdout)
    host, _, port = LISTEN.rpartition(":")
    log.info("router on %s -> %s", LISTEN, DOWNSTREAM)
    ThreadingHTTPServer((host or "0.0.0.0", int(port)), Handler).serve_forever()


if __name__ == "__main__":
    main()
