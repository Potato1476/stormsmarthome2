# Fog + Cloud Stream Processing for Smart-Home Energy IoT on Apache Storm

Source code, deployment files, measurement scripts and raw results for a two-tier
**fog + cloud** smart-home energy-monitoring pipeline built on Apache Storm.
This repository is the research artifact behind the paper in [`paper/`](paper/).

## System overview

```
[Publisher] ─MQTT─▶ [Local MQTT] ─▶ [fog-gateway ×N]  ── Slack alert (edge, no WAN needed)
                       (raw)        · EWMA z-score + hard-ceiling anomaly detector
                                    · 60 s aggregation
                                    · SQLite store-and-forward queue
                                             │ WAN (aggregated only)
                                             ▼
                                      [Cloud MQTT] ─▶ [fog-cloud: Storm topology on EC2]
                                                         Spout_aggregated → Bolt_cloudMerge
                                                             │ JDBC batch
                                                             ▼
                                                       [MySQL] ◀── [iot-data-api / home-web]
```

* **Gateway tier (edge).** One Storm topology per house (simulated gateways `gw-01…gw-08`,
  or a real Raspberry Pi 3). It ingests raw readings, detects anomalies locally, aggregates
  them, and buffers to disk while the cloud is unreachable.
* **Cloud tier (AWS EC2).** A Storm cluster merges the aggregated streams from all gateways
  and writes them to MySQL. A tag-aware scheduler places bolts on the right supervisors.
* **Operations layer.** Prometheus, Loki, Grafana, Jaeger/OTel and Alertmanager handle
  monitoring. An AIOps engine (`fog-monitoring/aiops`) runs a MAPE-K loop with reactive and
  proactive policies, and does root-cause analysis.

## Repository layout

| Path | Contents |
|---|---|
| [`fog-gateway/`](fog-gateway/) | Java (Maven) gateway topology: ingest, anomaly detection, aggregation, store-and-forward |
| [`fog-cloud/`](fog-cloud/) | Java (Maven) cloud topology, Storm images and the tag-aware scheduler |
| [`fog-monitoring/`](fog-monitoring/) | Prometheus, Grafana, Loki, Alloy, OTel, Alertmanager configs; AIOps engine and RCA service |
| [`cloud/webapp/`](cloud/webapp/) | `iot-data-api` (Node.js) and `home-next` (Next.js) homeowner web UI |
| [`infrastructure/`](infrastructure/) | Terraform for the AWS EC2 cloud node, plus start/stop scripts |
| [`deploy/`](deploy/) | GitOps deployment for docker compose (pinned image tags + pull agent) |
| [`docker-compose.*.yml`](.) | Compose stacks: `cloud` (EC2), `gateway` (8 simulated gateways + monitoring), `pi` (Raspberry Pi 3) |
| [`tools/`](tools/) | Experiment drivers, metric collectors, benchmark and report scripts, figure generation |
| [`results/`](results/) | Raw measurements (CSV/JSONL/logs), per-experiment reports and figures; see [`results/README.md`](results/README.md) |
| [`images/`](images/) | Final figures (`fig/*.pdf` from `tools/figures/`, Grafana captures in `fog/`, `mono/`) |
| [`paper/`](paper/) | LaTeX source of the paper (IEEEtran) |

## Requirements

* Docker and Docker Compose v2
* JDK 8+ and Maven (only to build the topologies outside Docker)
* Python 3.10+ (analysis scripts), Node.js 18+ (web UI, some tools)
* For the cloud tier: an AWS account and Terraform ≥ 1.5

## Running the system

```bash
# 1. Cloud node (EC2)
cd infrastructure/terraform && terraform init && terraform apply && cd -
cp .env.cloud.example .env.cloud        # fill in secrets
docker compose -f docker-compose.cloud.yml --env-file .env.cloud up -d

# 2. Gateways + monitoring (local machine)
cp .env.gateway.example .env.gateway    # set CLOUD_PUBLIC_IP etc.
docker compose -f docker-compose.gateway.yml --env-file .env.gateway up -d

# 3. Pre-flight check
bash tools/preflight.sh
```

To use a real Raspberry Pi 3 gateway instead, run `tools/pi_bootstrap.sh` and then
`tools/pi_deploy.sh` (they use `docker-compose.pi.yml` and `.env.pi.example`).

## Reproducing the experiments

| Experiment | Driver | Output |
|---|---|---|
| KB1: scalability ramp, 8 gateways vs. 1 | `tools/sim_scalability.sh`, `tools/measure_ramp.sh` | `results/remeasure/kb1a`, `kb1b`, `kb1_summary` |
| KB2: cloud outage → recovery (store-and-forward) | `tools/kb2_offline_recovery.sh`, `tools/kb2_e2e_check.py` | `results/remeasure/kb2a*`, `kb2_e2e` |
| Edge anomaly detection | `tools/run_anomaly_test.sh`, `tools/anomaly_score.py`, `tools/prove_alerts.py` | `results/remeasure/anomaly`, `results/alert_proof` |
| AIOps detector benchmark (vs. IForest / HST) | `tools/aiops_benchmark.py`, `tools/aiops_ml_benchmark.py` | `results/remeasure/aiops/benchmark` |
| AIOps policy (static / reactive / proactive), live | `tools/kb_aiops_campaign.sh`, `tools/aiops_policy_replay.py` | `results/remeasure/aiops` |
| Root-cause analysis | `tools/aiops_rca_eval.py`, `tools/rca_causal_check.py` | `results/remeasure/aiops/rca*` |
| Chaos / self-adaptation | `tools/kb_chaos.sh`, `tools/kb_adapt.sh` | `results/remeasure/chaos`, `adapt` |
| Ablation (where the CPU/WAN savings come from) | `tools/ablation_run.sh`, `tools/ablation_report.py` | `results/remeasure/ablation` |
| Tracing overhead | `tools/otel_overhead_ab.sh`, `tools/trace_breakdown.py` | `results/remeasure/aiops/tracing` |
| Energy | `tools/energy_report.sh`, `tools/energy_optimizer.js` | `results/remeasure/energy_*.csv` |

Use `tools/agg_runs.py` to aggregate repeated runs (mean ± 95% CI). Use
`tools/reset_fog.sh` to reset the stack between experiments. Run
`python3 tools/figures/charts.py` and `python3 tools/figures/diagrams.py` to regenerate
`images/fig/*.pdf`.

## Notes

* Real secrets go in the `.env.*` files, which are git-ignored. Only the `*.example`
  templates are committed.
* `cloud/webapp/**/cred.json` holds the default credentials for the MySQL container on the
  internal Docker network. Change them before you expose the database.
* Code comments and some per-experiment reports (`results/**/BAO_CAO_*.md`) are written in
  Vietnamese.

## Citation

See [`CITATION.cff`](CITATION.cff).
