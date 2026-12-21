# Attribution

This lab composes three Red Hat AI quickstarts as reusable building blocks (variable-N, N=3 here):

* **semantic-routing** — Content-aware routing to the model that fits the request. Structural routing rules plus lightweight classifier. Source quickstart in the praxis-lab factory (`semantic-routing-quickstart`).
* **token-cost** — Per-caller metering and budget enforcement. Prices `usage` from a single YAML rate table, emits `/spend/{caller}` and Prometheus metrics. Also used in the FinOps lab. Source: `token-cost-accounting-quickstart`.
* **evidence-gate** — Retrieval-grounded response gating. Verifies that responses cite approved evidence before forwarding. Reused in many labs. Source: `evidence-gate-quickstart`.

Additional attribution:

* **praxis-lab** — [Praxis AI Gateway lab](https://github.com/jkershawrh/praxis-lab) (Apache-2.0) — gateway patterns, BDD/EDD evidence model, and chart conventions.
* Original composition, Helm wiring, and Gradio journey UI are by the praxis-lab factory contributors (`jkershawrh/praxis-lab`).

No third-party logos are embedded. Any example data in `docs/evidence/` is synthetic.
