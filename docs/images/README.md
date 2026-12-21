# Images

- `architecture.svg` — mermaid export from `docs/ARCHITECTURE.md` (`npx @mermaid-js/mermaid-cli -i docs/ARCHITECTURE.md -o docs/images/architecture.svg`)
- `console-topology.png` — OpenShift Console → Developer → Topology, 4 pods Running (placeholder until live capture on Red Hat OpenShift 4.16)
- `console-routes.png` — Networking → Routes, pipeline + frontend Routes with edge TLS
- `console-secrets.png` — Workloads → Secrets, backend credential masked

No environment hosts are embedded — routes are captured with templated `${inference_endpoint}` values.
