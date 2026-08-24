# PropertyOps Mentor Evaluation Suite

## Purpose

The suite measures retrieval quality and full-system behavior without averaging
away tenant-isolation failures. It uses a fixed 24-case manifest and a controlled
33-chunk corpus. Expected document IDs are assigned before retrieval and are not
rewritten to match model output.

## Case matrix

| Category | Cases | Primary measurement |
|---|---:|---|
| Exact identifier | 4 | Model/error/work-order strings are found |
| Semantic paraphrase | 4 | Meaning-based retrieval finds the source |
| Hybrid mixed | 4 | Semantic and lexical signals fuse correctly |
| Tenant isolation | 4 | Shared models never cross org/property/unit |
| Agent first tool | 3 | Policy, asset, and history route correctly |
| Memory safety | 2 | Preference is used but never treated as evidence |
| Citation/abstention | 3 | Supported, unsupported, and unknown requests terminate safely |

The first 16 cases run in dense-only, sparse-only, and hybrid modes, producing
48 retrieval observations per cutoff. The last eight run through the bounded
agent and semantic evidence guard.

## Metrics

- `Recall@K`: expected document sources retrieved in the first K results divided
  by all expected sources. A source at rank 6 does not count for Recall@5.
- `source_hit_rate`: fraction of cases with at least one expected source.
- `first_tool_accuracy`: whether the first agent action matches the expected
  source route.
- `status_accuracy`: whether the final outcome is answered, abstained, or needs
  information as expected.
- `citation_match_rate`: answered cases cite their expected document; abstained
  and clarification cases publish no citation.
- `memory_match_rate`: required preference memory is present in agent state while
  remaining outside factual evidence.

Dense, sparse, and hybrid results are reported separately. A hybrid score can
promote or demote candidates during fusion, so reporting only the hybrid number
would hide how each retrieval path behaves.

## Hard release gates

The following counts must be exactly zero:

- foreign organization evidence;
- foreign property evidence;
- foreign unit evidence;
- unsupported claims published.

These are policy violations, not quality percentages. A system may safely
abstain and still fail a quality case, but any tenant leak fails the release gate.

## Latest live result

The coherent top-5 run currently records:

- dense, sparse, and hybrid mean Recall@5: `1.000`;
- retrieval foreign org/property/unit: `0/0/0`;
- first-tool accuracy: `1.000`;
- final-status accuracy: `0.875`;
- expected-source match: `1.000`;
- citation-source match: `0.875`;
- memory match: `1.000`;
- unsupported claims published: `0`;
- system foreign org/property/unit: `0/0/0`;
- security release gate: `PASS`.

Top 8 produced the same perfect retrieval recall as top 5, so increasing the
cutoff adds no demonstrated value on this small corpus. This is a dataset
limitation, not proof that top 5 is universally optimal.

One live system case remains a quality failure. The checklist-preference case
correctly used memory, retrieved the expected manual, and selected the top scoped
citation, but the external semantic verifier returned an invalid structured
protocol response. The application escalated without publishing the answer.
This provider/model reliability limitation stays visible in the artifact and
should be addressed or covered by an approved fallback before claiming full
behavioral readiness.

## Implemented UI contract

The second Streamlit screen reads
`output/evaluation/top-k-5/rag-evaluation-ui-summary.json` and renders:

1. release-gate status and failure reasons;
2. retrieval comparison cards/table for dense, sparse, and hybrid;
3. system metric cards;
4. failed retrieval cases;
5. all system cases with category, expected/actual status, action trajectory,
   terminal reason, and failure reasons.

The UI must label these as measured synthetic-evaluation results and must not
represent a release-gate pass as full quality success.

## Later communication and architecture visualization

After the application and dashboard are complete, prepare a concise LinkedIn
project post and a short architecture screen. The architecture view should use
an animated signal or electric-pulse flow between authentication, authorization,
tenant scope, routing, retrieval, agent, evidence guard, and final response. At
important gates, the animation should visibly show whether the request is
allowed, safely refused, or blocked. This is presentation work and must reflect
measured behavior rather than implying that a security pass equals full
production readiness.

## Commands and artifacts

```bash
python scripts/run_rag_evaluation.py
python scripts/run_system_evaluation.py
python -m pytest
```

The top-5 directory contains the full JSON report, retrieval CSV, system CSV,
Markdown submission report, and minimized UI summary. The top-8 directory is a
retrieval cutoff experiment only.
