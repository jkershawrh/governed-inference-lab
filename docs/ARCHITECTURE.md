# Governed Inference Lab — Architecture

Governed inference composes three concerns in series: route by content, price by usage, and prove by evidence.

```mermaid
flowchart LR
    Caller([Caller<br/>X-Lab-Caller]) --> Router{{Router<br/>semantic-routing<br/>structural + classifier}}

    Router --> Meter{{Meter<br/>token-cost<br/>pricing.yaml → ledger}}

    Meter --> Gate{{Gate<br/>evidence-gate<br/>verify citations}}

    Gate --> Backend([Backend<br/>Approved Model Service<br/>inference_endpoint])

    Backend -- "usage + content" --> Gate
    Gate -- "verdict: pass / block" --> Meter
    Meter -- "X-Meter-Cost<br/>budgets" --> Router
    Router --> Response[/"Response +<br/>X-Route-Label<br/>X-Gate-Verdict"/]

    Meter --> Ledger[(Ledger<br/>caller, model, tokens, cost)]
    Gate --> Audit[(Audit Log<br/>caller, verdict, evidence)]
    Router --> Metrics1[/"Prometheus<br/>per-label metrics"/]
    Meter --> Metrics2[/"Prometheus<br/>/spend + /metrics"/]
    Gate --> Metrics3[/"Prometheus<br/>gate metrics"/]

    classDef caller fill:#EEF2FF,stroke:#4F46E5;
    classDef stage fill:#1E1B4B,stroke:#1E2761,color:#fff;
    classDef backend fill:#FEF3C7,stroke:#D97706;
    class Caller caller;
    class Router,Meter,Gate stage;
    class Backend backend;
```

Re-export the image committed at `docs/images/architecture.svg`:

```bash
npx --yes @mermaid-js/mermaid-cli -i docs/ARCHITECTURE.md -o docs/images/architecture.svg
```

## Honesty rules (the contract this diagram encodes)

* Router structural rules (context-window, multimodal) fire before any classifier — they replace approaches measured failing.
* Meter unknown model → `cost 0` + `unmetered: true` (never silently priced).
* Gate without evidence → `block` (never silently passed).
* Caller identity is hashed before keying ledgers — never logged in cleartext.
* No hostname is hard-coded — all endpoints arrive via `inference_endpoint` / `retrieval_endpoint` at deploy time.
* Backend is an OpenShift AI LLMInferenceService (KServe) Route; any OpenAI-compatible endpoint may be used but the supported product path is Red Hat OpenShift AI 2.23+ on Intel Xeon + Intel accelerator nodes.

## Variable-N composition

This lab uses N=3 building blocks. The same pattern supports N=1..N:

* Token-cost also used in the FinOps lab standalone.
* Evidence-gate reused in many RAG and agent labs.
* Add or remove stages by editing `chart/values.yaml` and redeploying.
