# Route, Price, and Prove Every Inference Request

> **Launchpad Lab (75min) — Intel Flightpath** — Part of [Launchpad](https://github.com/jkershawrh/launchpad) and [Intel AI Launchpad](https://github.com/jkershawrh/intel-ai-launchpad). Composes `semantic-routing` + `token-cost` + `evidence-gate` into one governed inference pipeline. Also mirrored to Intel. See also: [docs.redhat.com/learn/ai-quickstarts](https://www.docs.redhat.com/learn/ai-quickstarts).
>
> **Work in progress** — This lab is under active development. APIs, charts, and content may change without notice.

75-minute lab composing semantic routing, token-cost metering, and evidence-gating into one governed inference pipeline on OpenShift.

## Table of Contents

- [Overview](#overview)
- [Detailed description](#detailed-description)
  - [See it in action](#see-it-in-action)
  - [Architecture diagrams](#architecture-diagrams)
- [Requirements](#requirements)
  - [Minimum hardware requirements](#minimum-hardware-requirements)
  - [Minimum software requirements](#minimum-software-requirements)
  - [Required user permissions](#required-user-permissions)
- [Deploy](#deploy)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
  - [Validating the deployment](#validating-the-deployment)
  - [Delete](#delete)
- [Repository structure](#repository-structure)
- [References](#references)
- [Technical details](#technical-details)
- [What this does not claim](#what-this-does-not-claim)
- [The contract](#the-contract)
- [Tags](#tags)
- [Attribution & maintenance plan](#attribution--maintenance-plan)

## Overview

Platform and governance teams need three guarantees on every inference request: it went to the right model, its cost was accounted for, and its answer can be traced to evidence. Without them, routing is ad-hoc, spend is opaque, and compliance review stalls. This lab composes three proven quickstarts — **semantic-routing**, **token-cost**, and **evidence-gate** — into a single 75-minute governed pipeline on Red Hat OpenShift. Each building block is independently reusable: token-cost also powers the FinOps lab, evidence-gate appears in many labs, and N is variable (here N=3).

## Detailed description

Inference governance is not a single proxy but a chain of concerns. A request must be **routed** by content to the backend model it deserves (code to a coder, trivial prompts away from a flagship model), **metered** so finance and platform share an auditable ledger, and **gated** so answers without supporting evidence do not reach callers. Running any one of these in isolation leaves gaps; running all three as separate integrations multiplies toil.

This lab wires the three quickstarts in series — Router → Meter → Gate → Backend — behind one OpenAI-compatible endpoint. The caller changes only a base URL. The router classifies content and selects a backend from its label map, the meter prices `usage` from a single YAML rate table and enforces per-caller budgets, and the evidence gate verifies that responses cite retrievable evidence before forwarding. Each component is a reusable building block: compose the same token-cost chart in the FinOps lab, reuse evidence-gate in RAG or agent labs, or vary N to add or remove stages.

Typical deployment: platform engineers operate the composed chart; workload owners see one endpoint; finance queries `/spend/{caller}`; compliance queries the gate audit log. All three concerns are satisfied without touching application code.

### See it in action

After install, the lab exposes a **Gradio journey UI** at the `governed-lab-frontend` Route.

* **Journey walkthrough:** Send a prompt in the Gradio UI — watch the router label, the meter cost header (`X-Meter-Cost`), and the gate verdict update in real time. Try a trivial prompt (routed to the small model), a code prompt (routed to the coder), and a prompt with no evidence (blocked by the gate).
* **API demo (3 min):** The same lifecycle is available via `curl` — see [Validating the deployment](#validating-the-deployment).
* **Walkthrough:** [Architecture & workflow](docs/ARCHITECTURE.md) explains each hop and its honesty rules.

### Architecture diagrams

![Governed inference pipeline: Caller → Router → Meter → Gate → Approved Model Service with metrics and audit](docs/images/architecture.svg)

*Architecture: caller → semantic router → cost meter → evidence gate → approved model service. Each hop emits metrics; the meter emits a ledger, the gate emits an audit log.*

Diagram source: `docs/ARCHITECTURE.md`'s `flowchart LR`. Re-export with `npx @mermaid-js/mermaid-cli -i docs/ARCHITECTURE.md -o docs/images/architecture.svg`.

## Requirements

### Minimum hardware requirements

**Governed pipeline (router + meter + gate + frontend):**

* CPU: 300m request / 2000m limit (aggregate)
* Memory: 512Mi request / 1Gi limit (aggregate)
* No GPU required for the pipeline itself
* Minimal persistent storage (optional ledgers < 100 MiB)

**Model backend(s):** bring at least one OpenAI-compatible inference endpoint (vLLM, TGI, or Red Hat OpenShift AI-served model) running on Intel Xeon processors and Intel accelerators. The chart does not deploy a model by default — supply an existing endpoint via `inference_endpoint`.

> If you bring your own model via MaaS (Model as a Service), no accelerator is required on the pipeline host. For on-cluster inference, schedule model pods on nodes with Intel accelerators.

### Minimum software requirements

* Red Hat OpenShift 4.14 or later (tested: 4.16+)
* Red Hat OpenShift AI 2.22 or later, *or* another reachable OpenAI-compatible model endpoint (recommended: served on Intel Xeon + Intel accelerator nodes via OpenShift AI)
* Intel Xeon-based nodes for the pipeline; Intel accelerator nodes for model serving (when serving on-cluster)
* `oc` CLI 4.14+ (authenticated to your cluster)
* `helm` CLI 3.12+
* Python 3.11+ on the workstation for local validation (optional)

### Required user permissions

Deployable by **regular project users with standard permissions** — no cluster-admin required.

Sufficient permissions:

* Create a project/namespace on the target cluster
* Create Deployments, Services, Routes, Secrets, and ConfigMaps inside that namespace
* Deploy Helm charts to that namespace

No `ClusterRole` or cluster-scoped creation is needed.

## Deploy

### Prerequisites

* Access to a Red Hat OpenShift cluster (see [Minimum software requirements](#minimum-software-requirements))
* `oc` and `helm` CLIs installed and `oc` logged in (`oc whoami` succeeds)
* At least one reachable OpenAI-compatible model endpoint and, if private, an API key for it
* Network egress from the pipeline pods to your model endpoint

### Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/jkershawrh/governed-inference-lab.git
   cd governed-inference-lab
   ```

2. Create a new project:

   ```bash
   PROJECT="governed-inference-lab"
   oc new-project ${PROJECT}
   ```

3. If your model endpoint is private, create a secret for the upstream credential:

   ```bash
   oc create secret generic governed-lab-backend \
     --from-literal=api-key="YOUR_API_KEY"
   ```

4. Install with Helm:

   ```bash
   helm install governed-lab ./chart --namespace ${PROJECT} \
     --set inference_endpoint="https://${inference_endpoint}" \
     --set inference_api_key.secretName=governed-lab-backend \
     --set inference_api_key.key=api-key
   ```

   > `inference_endpoint` must be the full base URL (e.g., `https://my-model.example.com`), **without** a trailing `/v1/chat/completions`. The chart never hard-codes a host — supply it at install time.

5. Wait for rollout:

   ```bash
   oc rollout status deploy/governed-lab-router -n ${PROJECT} --timeout=180s
   oc rollout status deploy/governed-lab-meter -n ${PROJECT} --timeout=180s
   oc rollout status deploy/governed-lab-gate -n ${PROJECT} --timeout=180s
   ```

### Validating the deployment

We show both paths — use either; both prove the same chain.

**Option A — Terminal (`oc` + `curl`)**

1. Check pods:

   ```bash
   oc get pods -n ${PROJECT}
   # expect: governed-lab-router, governed-lab-meter, governed-lab-gate, governed-lab-frontend Running
   ```

2. Get the pipeline URLs:

   ```bash
   LAB_URL="https://$(oc get route governed-lab -n ${PROJECT} -o jsonpath='{.spec.host}')"
   FRONTEND_URL="https://$(oc get route governed-lab-frontend -n ${PROJECT} -o jsonpath='{.spec.host}')"
   echo "${LAB_URL}" ; echo "${FRONTEND_URL}"
   ```

3. Send a governed request and observe all three stages:

   ```bash
   curl -sf -H 'X-Lab-Caller: alice' -H 'Content-Type: application/json' \
     -d '{"model":"YOUR_MODEL_NAME","messages":[{"role":"user","content":"Write a Python function to reverse a string."}],"max_tokens":64}' \
     "${LAB_URL}/v1/chat/completions" | jq .

   curl -sf "${LAB_URL}/spend/alice" | jq .          # Meter ledger — leave with this for Finance
   curl -sf "${LAB_URL}/gate/audit?caller=alice" | jq .  # Gate audit — leave with this for Compliance
   curl -sf "${LAB_URL}/metrics" | head -40
   ```

4. Or open the Gradio journey UI at `${FRONTEND_URL}` — send a prompt, watch Router label → Meter cost → Gate verdict update live.

**Option B — OpenShift Console (no terminal)**

1. **Developer → Topology → governed-inference-lab** — 4 pods (router/meter/gate/frontend) should be dark-blue (Running). Click a pod → Logs to see `Router selected label=code` / `Meter cost=$0.0012` / `Gate verdict: pass`.

   ![Topology view — four governed services Running](docs/images/console-topology.png)

2. **Networking → Routes → governed-lab** → Location URL → copy. Same for `governed-lab-frontend`.

   ![Routes — pipeline and frontend Routes with edge TLS](docs/images/console-routes.png)

3. **Secrets → governed-lab-backend** confirms the API key is mounted (value hidden) — learner shows this to prove the pipeline is wired without exposing the key.

   ![Secrets — backend credential mounted, value masked](docs/images/console-secrets.png)

4. **Observe → Metrics** (or `curl /metrics` from the Route) — `meter_cost_total` and `gate_verdict_total` increment as you use the Gradio UI.

> **Screenshots:** `docs/images/console-*.png` are placeholders until captured live on the execution cluster (Red Hat OpenShift 4.16 + OpenShift AI). Both paths produce the same leave-artifacts: the ledger JSON and audit JSON you export from the Gradio UI or `curl`.

### Delete

```bash
helm uninstall governed-lab --namespace ${PROJECT}
oc delete project ${PROJECT}
```

## Repository structure

```
.
├── README.md
├── LICENSE
├── chart/
│   ├── Chart.yaml
│   ├── values.yaml
│   └── templates/
│       ├── deployment.yaml
│       ├── service.yaml
│       └── route.yaml
├── docs/
│   ├── ARCHITECTURE.md
│   ├── ATTRIBUTION.md
│   ├── MAINTAINERS.md
│   └── images/
│       └── architecture.svg
├── .env.example
└── .gitignore
```

## References

* Semantic Routing quickstart — content-aware model selection
* Token Cost Accounting quickstart — per-caller metering and budgets
* Evidence Gate quickstart — retrieval-grounded response gating
* Red Hat OpenShift AI documentation
* OpenAI Chat Completions API reference

## Technical details

The lab composes three OpenAI-compatible proxies in series. The **router** applies structural rules (context-window, multimodal) before a lightweight classifier; the **meter** reads `usage` from the upstream response and prices it from `pricing.yaml`; the **gate** checks that the response cites evidence from an approved retrieval index. Each component is independently deployable — this chart wires them together with ClusterIP Services and a single external Route. The variable-N pattern means you can add or remove stages by editing `chart/values.yaml` and `chart/templates/deployment.yaml`.

## What this does not claim

* This lab **does not** train, fine-tune, or host models — it governs traffic to an externally supplied inference endpoint.
* It **does not** provide a retrieval index — the evidence gate assumes a reachable index at `${retrieval_endpoint}` (configure when using the gate).
* It **does not** replace a full FinOps platform or GRC system — it provides request-level metering and gating with Prometheus metrics for integration into those systems.
* It **does not** guarantee semantic correctness of routing — routing labels are heuristic and should be validated against your workload.
* Latency and throughput numbers, where cited, are from the component quickstarts and are not re-benchmarked as a composed pipeline in this lab.

## The contract

All external dependencies are supplied at deploy time. No hostnames are hard-coded in the chart or source.

| Variable | Purpose | Example |
|---|---|---|
| `inference_endpoint` | Approved model service base URL (no trailing `/v1`) | `https://my-model.example.com` |
| `inference_api_key` | API key for the model endpoint (via Secret) | `secretName: governed-lab-backend` |
| `retrieval_endpoint` | Evidence index for gate verification (optional) | `https://my-retrieval.example.com` |
| `pricing_config` | Per-model $/1K rates and budgets (ConfigMap) | `models: { default: { prompt_per_1k: 0.005 } }` |

Copy `.env.example` to your local `.env` for workstation development — never commit real values.

## Tags

`governed-inference` `openshift-ai` `rh-ai-quickstart` `semantic-routing` `token-cost` `evidence-gate` `work-in-progress`

## Attribution & maintenance plan

> **Work in progress** — Content, APIs, and Helm values may change. Pin to a tagged release for stable use.

This lab composes three quickstarts as reusable building blocks (variable-N, N=3 here):

* **semantic-routing** — content-aware routing to the model that fits the request
* **token-cost** — per-caller metering and budget enforcement (also used in the FinOps lab)
* **evidence-gate** — retrieval-grounded gating (reused in many labs)

See [ATTRIBUTION.md](docs/ATTRIBUTION.md) for full citations. Original composition and Helm wiring by the praxis-lab factory contributors (`jkershawrh/praxis-lab`), licensed Apache-2.0.

**Maintenance:** Issues and PRs welcome. Breaking changes will be noted in release notes. The lab tracks upstream quickstart releases and updates the wiring when component contracts change.
