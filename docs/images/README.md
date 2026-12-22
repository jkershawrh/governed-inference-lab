# Images

Console screenshots for evidence bundles — capture from OpenShift Console on `launchpad-flightpath-candidate` (Flightpath, OpenShift 4.21).

## Required screenshots

| File | Console location | What to capture | Status |
|------|------------------|-----------------|--------|
| `architecture.svg` | — | Mermaid export from `docs/ARCHITECTURE.md`: `npx --yes @mermaid-js/mermaid-cli -i docs/ARCHITECTURE.md -o docs/images/architecture.svg` | ✅ Committed |
| `console-topology.png` | Developer → Topology (`governed-inference-lab` project) | 4 pods `Running`: `router`, `meter`, `gate`, `frontend`; Deployments healthy | 📸 Placeholder — replace with live capture |
| `console-routes.png` | Networking → Routes (`governed-inference-lab` project) | 2 Routes: `governed-inference-lab-*` and `frontend`, both `edge` TLS, hosts visible | 📸 Placeholder — replace with live capture |
| `console-secrets.png` | Workloads → Secrets (`governed-inference-lab` project) | Backend credential `Secret` present, value masked | 📸 Placeholder — replace with live capture |
| `console-builds.png` | Builds → BuildConfigs (`governed-inference-lab` project) | 4 builds `Complete` in ~40s: `governed-lab-router-1`, `meter-1`, `gate-1`, `frontend-1`, native AMD64 | 📸 Placeholder — replace with live capture |

## How to capture

1. Log into Flightpath console: `https://console-openshift-console.apps.<flightpath-domain>`
2. Switch to Developer perspective, project `governed-inference-lab`.
3. For each screenshot above, use browser screenshot (Cmd+Shift+4 on macOS) — include the project selector and timestamps where visible.
4. Save as PNG under `docs/images/` with exact filenames above.
5. Re-commit: `git add docs/images/*.png && git commit -m "docs: add console screenshots"`.

## Hygiene

- No environment hosts are embedded in committed docs — routes in markdown use templated `${inference_endpoint}` or `<flightpath-domain>` placeholders.
- Secrets screenshots must show the key name only — values are masked by Console.
- Evidence markdown at `docs/evidence/2026-12-21-governed-chain.md` references these images as `../images/console-*.png`.

## Current evidence

- Live evidence: [`docs/evidence/2026-12-21-governed-chain.md`](../evidence/2026-12-21-governed-chain.md) — governed chain on Flightpath via Praxis (2026-12-21)
