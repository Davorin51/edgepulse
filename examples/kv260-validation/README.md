# EdgePulse: physical KV260 telemetry and recovery

**83 real telemetry samples, a 180-second baseline, and 3 of 3 controlled recovery cycles.**

A portable EdgePulse v0.3.0 agent ran as a normal user on an AMD Kria KV260 (Ubuntu 22.04.5 LTS, ARM64) using a separate Python 3.12.16 runtime. A local host received telemetry over an isolated Ethernet link and SSH tunnel. The backend simulator was disabled. The board and Ethernet stayed up; only the agent process was stopped and restarted.

| Cycle | Last sample → offline incident | First returning sample → resolved | Gap between samples | Ethernet ping |
|---|---:|---:|---:|---|
| 1 | 12.64 s | 0.79 s | 35.86 s | PASS |
| 2 | 12.55 s | 0.16 s | 36.40 s | PASS |
| 3 | 12.04 s | 2.52 s | 36.53 s | PASS |

Each cycle opened a distinct incident and resolved the same incident after telemetry resumed. Board boot identity was unchanged. Median / p95 sample interval outside the three controlled gaps: **3.05 / 3.05 s**, nominal 3 s. Separately, **148 release tests** passed on host Python 3.13.5.

## Explore the evidence
- Open [dashboard.html](dashboard.html) locally for the chart and incident times; no server needed.
- [summary.json](summary.json), [phase-evidence.json](phase-evidence.json), and [telemetry.csv](telemetry.csv) contain the observations. Times are relative to the first accepted sample.
- Run **python3 check_evidence.py** for an offline consistency check. It does not rerun the device.

## Repeat the physical test
1. Pin [EdgePulse v0.3.0](https://github.com/Davorin51/edgepulse/releases/tag/v0.3.0). Run the backend on an isolated lab host with simulator off and unique read/ingestion tokens; keep the endpoint private.
2. Build the [portable agent](https://github.com/Davorin51/edgepulse/blob/v0.3.0/docs/portable-agent.md) on the host. Run it on the target as a normal user with Python 3.11+ and nominal 3-second interval.
3. Follow the [real-device validation runbook](https://github.com/Davorin51/edgepulse/blob/v0.3.0/docs/real-device-validation.md). Observe baseline for 180 s. Repeat three times: stop just the agent; verify the target still responds to ping; wait to 15 s after stop; observe offline for 16 s; restart the same device ID and observe recovery for 26 s. Confirm the incident ID is unchanged across open and resolved states. Verify the target boot ID is unchanged across the run.

## Scope
One board, one lab run. This demonstrates telemetry-loss detection and recovery, **not diagnosis of a network outage or hardware failure**. No cable pull, board reboot, temperature measurement, fleet-scale test, or uptime SLA. An earlier link-local run was interrupted before baseline passed; this report covers the isolated IPv4 rerun only. Software tests are not included in the hardware sample count.

## Separate logs-only replay check

The parser accepted a **previously captured** physical KV260 UART log (100 firmware-reported matching calls; average service time 29.192 ms). A deliberately truncated copy was flagged incomplete. A separate copy with a **synthetic +10.00%** service time change was flagged as a regression against a 5% threshold. This was an offline replay, not a new FPGA benchmark or a measured performance regression. The parser does not independently verify the firmware's logits. See [uart-replay-checks.json](uart-replay-checks.json) and [test-environment.json](test-environment.json).
