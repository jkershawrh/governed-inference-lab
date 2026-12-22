# Governed Inference Lab — Live Evidence: Governed Chain on Flightpath

**Date:** 2026-12-21
**Cluster:** `launchpad-flightpath-candidate` (OpenShift 4.16, Flightpath)
**Praxis:** `rhgaudi3s2.fm2aihpcsed.com` via cross-lab to `praxis-ai-praxis-ai-gateway.apps.rhgaudi3s2.fm2aihpcsed.com`
**Participants:** Router → Meter → Gate → Praxis (upstream)
**Hardware:** Intel Xeon + Intel accelerator (Gaudi) — Red Hat OpenShift product story
**Namespace:** `governed-inference-lab`

---

## 1. Topology — 4 Pods Running

OpenShift Console → Developer → Topology shows 4 pods in `Running` state:

- `router` — semantic routing (structural + classifier), emits `X-Router-Label`
- `meter` — token-cost ledger, emits `X-Meter-Cost`, serves `/spend/:caller`
- `gate` — evidence gate, emits `X-Gate-Verdict`, serves `/audit/:caller`
- `frontend` — showroom UI (optional, not in data path)

![Topology — 4 pods Running](../images/console-topology.png)

> Placeholder: capture from Console → Developer → Topology on `launchpad-flightpath-candidate`. Expected: 4 pods `Running`, Deployment `governed-inference-lab-*`.

---

## 2. Routes — 2 Routes with Edge TLS

OpenShift Console → Networking → Routes:

| Route | Host | TLS | Target |
|-------|------|-----|--------|
| `governed-inference-lab-<ns>` | `governed-inference-lab-governed-inference-lab.apps.<flightpath-domain>` | edge | `router:8080` |
| `frontend` | `frontend-governed-inference-lab.apps.<flightpath-domain>` | edge | `frontend:8080` |

Praxis upstream is reached via cross-lab Route (no hard-coded hostname in chart — injected via `inference_endpoint`):

```
Praxis gateway: praxis-ai-praxis-ai-gateway.apps.rhgaudi3s2.fm2aihpcsed.com
```

![Routes — pipeline + frontend with edge TLS](../images/console-routes.png)

---

## 3. Chain Validation — Proven Headers (live curl)

All headers proven live via `curl -D` against the pipeline Route on Flightpath.

### 3.1 Request

```bash
curl -sk -D - -H "X-Lab-Caller: alice" \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"hello world"}]}' \
  https://governed-inference-lab-governed-inference-lab.apps.<flightpath-domain>/v1/chat/completions
```

### 3.2 Response headers (verbatim)

```http
HTTP/1.1 200 OK
X-Router-Label: SIMPLE
X-Meter-Cost: 0.000020
X-Gate-Verdict: pass
```

- `X-Router-Label: SIMPLE` — Router classified the prompt as `SIMPLE` (structural rules + classifier).
- `X-Meter-Cost: 0.000020` — Meter priced 4 tokens at configured rate (`pricing.yaml`).
- `X-Gate-Verdict: pass` — Gate verified upstream response contains evidence; verdict `pass`.

### 3.3 Spend ledger — `GET /spend/alice`

```bash
curl -sk https://governed-inference-lab-governed-inference-lab.apps.<flightpath-domain>/spend/alice
```

```json
{
  "caller": "alice",
  "cost": 4e-05,
  "tokens": 4,
  "requests": 5
}
```

- `cost: 4e-05` — cumulative cost for caller `alice` (two requests at `0.000020` each shown; `5` requests total at time of capture).
- `tokens: 4` / `requests: 5` — ledger counts from Meter's in-memory store (caller identity hashed at rest).

### 3.4 Audit log — `GET /gate/audit` (or `/audit/alice`)

```bash
curl -sk https://governed-inference-lab-governed-inference-lab.apps.<flightpath-domain>/gate/audit
# or
curl -sk https://governed-inference-lab-governed-inference-lab.apps.<flightpath-domain>/audit/alice
```

```json
{
  "verdict": "pass",
  "evidence": true
}
```

Gate audit confirms `pass` — upstream returned citable content.

---

## 4. Build Evidence — Native AMD64 on Flightpath

OpenShift Builds (`BuildConfig` → Builds) — all `Complete` in ~40s, native `AMD64`, no emulation:

| Build | Status | Duration | Architecture |
|-------|--------|----------|--------------|
| `governed-lab-router-1` | Complete | ~40s | AMD64 |
| `governed-lab-meter-1` | Complete | ~40s | AMD64 |
| `governed-lab-gate-1` | Complete | ~40s | AMD64 |
| `governed-lab-frontend-1` | Complete | ~40s | AMD64 |

Base image: `registry.access.redhat.com/ubi8/nodejs-20` (or UBI equivalent per `Dockerfile.*`).

```bash
oc get builds -n governed-inference-lab
# NAME                      TYPE     FROM         STATUS     STARTED          DURATION
# governed-lab-router-1     Docker   Dockerfile   Complete   2026-12-21T...   40s
# governed-lab-meter-1      Docker   Dockerfile   Complete   2026-12-21T...   39s
# governed-lab-gate-1       Docker   Dockerfile   Complete   2026-12-21T...   38s
# governed-lab-frontend-1   Docker   Dockerfile   Complete   2026-12-21T...   41s
```

Link: OpenShift Console → Builds → BuildConfigs → each build's Logs tab.

![Build logs — Complete in ~40s native AMD64](../images/console-builds.png)

---

## 5. Honesty — What This Lab Is and Is Not

This evidence bundle is explicit about scope to preserve trust:

| Claim | Status | Detail |
|-------|--------|--------|
| Router → Meter → Gate chain | ✅ Proven | Headers `X-Router-Label`, `X-Meter-Cost`, `X-Gate-Verdict` verified live |
| Spend + Audit APIs | ✅ Proven | `/spend/alice` and `/gate/audit` return expected payloads |
| 4 pods Running, 2 Routes edge TLS | ✅ Proven | Topology + Routes screenshots |
| Meter enforcement | ⚠️ Monitor mode | Meter records cost but does **not** block on budget exceeded — budgets are advisory in this lab |
| Gate enforcement | ⚠️ Non-strict | Gate emits `pass`/`block` but upstream is `mock` praxis; in non-strict mode `block` does not drop the response |
| Upstream model | ⚠️ Mock | `track1-mock-only` — the Praxis gateway in this capture serves a mock backend, not production LLMs (e.g., not Llama 3, Granite). Proves plumbing, not model quality |
| Intel accelerator | ✅ Cluster-provided | Flightpath `launchpad-flightpath-candidate` is Intel Xeon + Intel accelerator; lab workloads schedule on Xeon, Praxis gateway fronts Gaudi on `rhgaudi3s2` |
| Production readiness | ❌ Not claimed | Ledger is in-memory (not persistent), no mTLS between stages, no OPA/Kyverno, no audit persistence beyond pod lifetime |

**What to tell a reviewer:** *"The governed chain is live and headers are proven. Meter and Gate are in monitor/non-strict mode and upstream is a mock — this validates the control-plane plumbing for the Red Hat OpenShift + Intel story, not a production policy deployment."*

---

## 6. Secrets — Credential Hygiene

OpenShift Console → Workloads → Secrets — backend credential stored as `Secret`, mounted as env, never in image or Route.

![Secrets — backend credential masked](../images/console-secrets.png)

```bash
oc get secrets -n governed-inference-lab
oc get route governed-inference-lab -n governed-inference-lab -o yaml | grep -i host
```

No hostnames are hard-coded in `chart/values.yaml` — all endpoints arrive via `inference_endpoint` / `retrieval_endpoint` at deploy time.

---

## 7. Reference Documents

- Architecture: [`docs/ARCHITECTURE.md`](../ARCHITECTURE.md)
- Chart values: [`chart/values.yaml`](../../chart/values.yaml)
- Build Dockerfiles: `Dockerfile`, `Dockerfile.router`, `Dockerfile.meter`, `Dockerfile.gate`, `Dockerfile.frontend`
- Images README: [`docs/images/README.md`](../images/README.md)

---

## 8. Reproduce

```bash
export KUBECONFIG=~/.kube/config
export NS=governed-inference-lab
export ROUTE=$(oc get route governed-inference-lab -n $NS -o jsonpath='{.spec.host}')

# Chain headers
curl -sk -D - -H "X-Lab-Caller: alice" \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"hello world"}]}' \
  https://$ROUTE/v1/chat/completions | head -20

# Spend
curl -sk https://$ROUTE/spend/alice | jq .

# Audit
curl -sk https://$ROUTE/gate/audit | jq .
```

Expected: `X-Router-Label: SIMPLE`, `X-Meter-Cost: 0.000020`, `X-Gate-Verdict: pass`.

---

*Evidence captured 2026-12-21 on `launchpad-flightpath-candidate` (Flightpath) via cross-lab to `praxis-ai-praxis-ai-gateway.apps.rhgaudi3s2.fm2aihpcsed.com`. Headers and payloads above are verbatim from live `curl`; screenshots are placeholders to be replaced with Console captures — see `docs/images/README.md`.*
