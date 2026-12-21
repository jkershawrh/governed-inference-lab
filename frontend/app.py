"""Gradio journey UI for governed-inference-lab: Router → Meter → Gate → Backend."""
import os
import requests
import gradio as gr

ROUTER = os.environ.get("ROUTER_URL", os.environ.get("LAB_URL", "http://governed-lab-router:8080"))
DEFAULT_MODEL = os.environ.get("LAB_MODEL", "governed-model")

CSS = ".gradio-container { max-width: 980px !important; } footer { display: none !important; }"

def ask(caller, prompt):
    caller = (caller or "alice").strip() or "alice"
    if not prompt.strip():
        return "Enter a prompt.", "", "", "", ""
    headers = {"X-Lab-Caller": caller, "X-Meter-Caller": caller, "Content-Type": "application/json"}
    try:
        r = requests.post(f"{ROUTER}/v1/chat/completions", headers=headers,
                          json={"model": DEFAULT_MODEL, "messages": [{"role": "user", "content": prompt}], "max_tokens": 256},
                          timeout=90)
        label = r.headers.get("X-Router-Label", "?")
        rule = r.headers.get("X-Router-Rule", "")
        cost = r.headers.get("X-Meter-Cost", "?")
        tokens = r.headers.get("X-Meter-Tokens", "?")
        remaining = r.headers.get("X-Meter-Remaining", "—")
        verdict = r.headers.get("X-Gate-Verdict", "?")
        router_info = f"**Router:** `{label}` — {rule}"
        meter_info = f"**Meter:** ${cost} · {tokens} tokens · remaining: {remaining}"
        gate_info = f"**Gate:** `{verdict}`"
        if r.status_code >= 400:
            body = r.json() if "json" in r.headers.get("Content-Type","") else r.text
            return f"**{r.status_code}** {body}", router_info, meter_info, gate_info, ""
        body = r.json()
        answer = body["choices"][0]["message"]["content"] if body.get("choices") else str(body)
        # ledger
        try:
            spend = requests.get(f"{ROUTER}/spend/{caller}", headers=headers, timeout=10).json()
            ledger = f"${spend.get('cost',0):.6f} · {spend.get('tokens',0)} tokens · {spend.get('requests',0)} reqs"
            if spend.get("by_model"):
                ledger += "\n" + "\n".join(f"  {m}: ${v['cost']:.6f} ({v['requests']} reqs)" for m, v in spend["by_model"].items())
        except Exception:
            ledger = "(ledger unavailable)"
        # audit
        try:
            audit = requests.get(f"{ROUTER}/gate/audit?caller={caller}", headers=headers, timeout=10).json()
            if isinstance(audit, list) and audit:
                last = audit[-1]
                audit_txt = f"{last.get('verdict')} — {last.get('reason','')}"
            else:
                audit_txt = "—"
        except Exception:
            audit_txt = "—"
        return str(answer), router_info, meter_info, gate_info, f"**Ledger:** {ledger}\n\n**Audit (last):** {audit_txt}"
    except Exception as e:
        return f"Error: {e}", "", "", "", ""

with gr.Blocks(css=CSS, title="Governed Inference — Route · Price · Prove") as demo:
    gr.Markdown("# 🔐 Governed Inference — Route · Price · Prove\nOne endpoint, three guarantees: routed to the right model · cost metered · evidence gated.")
    with gr.Row():
        caller = gr.Textbox(label="Caller (X-Lab-Caller)", value="alice", scale=1)
    prompt = gr.Textbox(label="Prompt", lines=4, placeholder="Write a Python function to reverse a string…")
    btn = gr.Button("Send through governed pipeline", variant="primary")
    answer = gr.Markdown(label="Response")
    router_box = gr.Markdown(label="Router")
    meter_box = gr.Markdown(label="Meter")
    gate_box = gr.Markdown(label="Gate")
    ledger_box = gr.Markdown(label="Ledger + Audit")
    gr.Markdown("_Try: trivial prompt → SIMPLE, code prompt → CODE, evidence-seeking prompt without citations → gate block. `X-Meter-Cost` and `X-Gate-Verdict` headers flow end-to-end._")
    btn.click(ask, [caller, prompt], [answer, router_box, meter_box, gate_box, ledger_box])
    prompt.submit(ask, [caller, prompt], [answer, router_box, meter_box, gate_box, ledger_box])

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)
