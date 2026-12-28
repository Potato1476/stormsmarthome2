# results/

Raw measurements and per-experiment reports. Each folder holds the CSV/JSONL/log output
of its driver script (see the table in the top-level `README.md`) and a `BAO_CAO_*.md`
report (in Vietnamese).

| Folder | Experiment |
|---|---|
| `remeasure/kb1a`, `kb1b`, `kb1_summary` | KB1 scalability: 8 gateways (A) vs. 1 gateway (B) |
| `remeasure/kb2a*`, `kb2_e2e` | KB2 cloud outage → recovery, store-and-forward |
| `remeasure/anomaly` | Edge anomaly detector evaluation |
| `remeasure/aiops` | AIOps: detector benchmark, policy comparison, RCA (`rca`, `rca_p6`, `rca_ext`), SLO, tracing |
| `remeasure/chaos`, `adapt` | Fault injection and self-adaptation runs |
| `remeasure/ablation` | Ablation of CPU / WAN savings (`runs.jsonl`, `latency.jsonl`, `completion.jsonl`) |
| `remeasure/energy_*.csv` | Energy measurements |
| `alert_proof/` | Timestamped evidence of edge Slack alerts firing and resolving |

`remeasure/BAO_CAO_SO_SANH_CUOI.md` is the final fog-vs-centralized comparison.
`remeasure/BAO_CAO_TONG_HOP_FOG.md` is the overall summary.
