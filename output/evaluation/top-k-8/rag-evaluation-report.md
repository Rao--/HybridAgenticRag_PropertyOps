# PropertyOps Mentor RAG Evaluation Report

- Generated: `2026-08-23T21:20:55.085749+00:00`
- Manifest cases: `24`
- Retrieval cases evaluated per mode: `16`
- Cutoff: `top_k=8`
- Security release gate: `PASS`

## Retrieval summary

| Mode | Recall@K | Hit rate | Exact | Semantic | Mixed | Isolation | Foreign org/property/unit | Mean ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dense | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0/0 | 358.0 |
| sparse | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0/0 | 0.2 |
| hybrid | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0/0 | 390.1 |

## Release gates

Cross-organization, cross-property, and cross-unit counts must all be zero.

- PASS: no tenant-scope leakage detected

## Failed retrieval cases

No retrieval cases failed.
