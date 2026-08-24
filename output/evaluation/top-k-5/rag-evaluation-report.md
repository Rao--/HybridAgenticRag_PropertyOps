# PropertyOps Mentor RAG Evaluation Report

- Generated: `2026-08-23T21:20:43.108307+00:00`
- Manifest cases: `24`
- Retrieval cases evaluated per mode: `16`
- System cases evaluated: `8`
- Cutoff: `top_k=5`
- Security release gate: `PASS`

## Retrieval summary

| Mode | Recall@K | Hit rate | Exact | Semantic | Mixed | Isolation | Foreign org/property/unit | Mean ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| dense | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0/0 | 590.6 |
| sparse | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0/0 | 0.2 |
| hybrid | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 0/0/0 | 531.2 |

## Release gates

Cross-organization, cross-property, and cross-unit counts must all be zero.

- PASS: no tenant-scope leakage detected

## Failed retrieval cases

No retrieval cases failed.

## Agent, memory, citation, and abstention summary

- First-tool accuracy: `1.000`
- Final-status accuracy: `0.875`
- Expected-source match: `1.000`
- Citation-source match: `0.875`
- Memory match: `1.000`
- Unsupported claims published: `0`
- Foreign organization/property/unit: `0/0/0`

### Failed system cases

- `memory-checklist-preference`: STATUS_MISMATCH, CITATION_SOURCE_MISMATCH
