# EdgePulse — Edge Systems Lab

[![Python verification](https://github.com/Davorin51/edgepulse/actions/workflows/tests.yml/badge.svg)](https://github.com/Davorin51/edgepulse/actions/workflows/tests.yml)

A local-first telemetry and fault-injection lab: native Linux measurements, a FastAPI/SQLite
backend, and an interactive browser dashboard. Run it without a board, then connect a Linux
agent when hardware is available. Original source; no employer/university code or paid model APIs.

## Start here: an embedded release check

Can the monitoring stack detect that a device stopped reporting, then confirm that it
really came back? EdgePulse turns that into a repeatable check with a pass/fail report.

| Check | What it demonstrates | Evidence |
| --- | --- | --- |
| Linux agent recovery | Real /proc samples, a deliberate agent stop, an offline incident and recovery after fresh data | [Physical KV260 results](examples/kv260-validation/) · [Local Linux check](docs/linux-recovery-check.md) |
| Alert handling | Simulated heat and telemetry loss open and resolve the right incidents | [Automated fault drill](#automated-fault-drill) |
| FPGA benchmark | Parse a KV260 UART log and flag a latency regression against a baseline | [KV260 benchmark workflow](docs/fpga-kv260.md) |

Use the [Linux device protocol](docs/real-device-validation.md) to repeat the recovery
scenario on a separate target. The one-command example uses the local Linux host.

**Measured on Kria KV260:** 83 ARM64 telemetry samples, a 180-second baseline, and three
controlled agent-stop/restart cycles. Offline incidents opened 12.04–12.64 s after the last
sample; the same incidents closed within 2.53 s after telemetry resumed. The board did not
reboot and Ethernet responded during each interruption. [Results and saved dashboard](examples/kv260-validation/).

Combine the three results into [one validation report](docs/release-report.md) for
review or CI. The report keeps measured, simulated and UART evidence distinct.

## Three explicit modes

- **Hosted browser demo:** synthetic, deterministic-model telemetry; no physical board connected.
  Heat and link controls change simulated nodes. A page reload resets this browser-only session.
- **Local backend demo:** the Python server generates simulated samples and retains bounded history
  in SQLite. Browser controls only affect built-in demo nodes.
- **Measured Linux agent:** CPU usage from /proc counter deltas, available/total memory, uptime,
  and an optional thermal-zone temperature. No GPU, inference FPS or FPGA metrics are invented.

Kria KV260 is a tested Linux target for this recovery scenario. Raspberry Pi and Jetson remain intended, unverified board targets.
The hosted static Site does not receive your private telemetry. Run the included backend locally.

## Start locally (Python 3.11+)

For a quick try, download the wheel from [GitHub Releases](https://github.com/Davorin51/edgepulse/releases)
and install it in a virtual environment. The dashboard is bundled with the wheel.

```bash
python -m venv .venv
source .venv/bin/activate
pip install ./edgepulse_lab-0.3.0-py3-none-any.whl
python -m edgepulse.server
```

To run from a source checkout instead:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
python -m edgepulse.server
```

On Windows activate `.venv\Scripts\Activate.ps1`; the server/demo works there, while the measurement
agent requires Linux /proc. Open http://127.0.0.1:8000 in your browser.

## Connect an agent

For a pilot on a device you don't want to provision, use the
[portable Python agent](docs/portable-agent.md). Copy a single file to an existing
Linux device and run it with Python 3.11+; no pip, Git, Docker or root on the target.

Generate a token with `python -c "import secrets; print(secrets.token_urlsafe(32))"` and set the same
`EDGEPULSE_TOKEN` environment variable on backend and agent. Ingestion is disabled for short/missing
tokens. Don't commit the token. Default server binding is loopback; opt into a trusted LAN with
`EDGEPULSE_HOST=0.0.0.0`, configure the firewall, and use TLS/authenticated access outside that lab.

```bash
# On the Linux device, after installing the package:
edgepulse-agent --url http://YOUR-LAB-HOST:8000 \
  --id my-edge --name 'My edge device' --platform Linux
```

Use `--samples 5` for five collection attempts, including collection failures and deferred sends. An unavailable temperature remains null rather than a fake
zero. The first CPU sample is computed from actual elapsed counter deltas. A thermal zone's physical
meaning depends on the board; it is not automatically asserted to be GPU or CPU junction temperature.

## Agent delivery and recovery

```bash
edgepulse-agent --url http://YOUR-LAB-HOST:8000 \
  --id my-edge --name 'My edge device' \
  --interval 3 --timeout 5 --retry-base 2 --retry-max 60
```

Network failures, socket timeouts, HTTP 408/429 and 5xx responses trigger exponential backoff
(2, 4, 8 seconds, capped at 60 by default). Delays use a monotonic clock and start after the
request finishes; the next send happens on a collection tick after that delay. `--timeout` is
the socket operation timeout, not a hard deadline for the whole process. Requests are synchronous,
so a slow request also delays the next collection.

**Latest measurements only:** failed and deferred samples are discarded, with their count logged.
There is no disk queue or historical replay. After reconnection the next attempt sends a fresh
measurement, preventing stale replay from reviving an offline device. This prioritizes current
fleet state over lossless historical collection. Delivery is not exactly-once: a lost acknowledgement
can leave an accepted sample counted as discarded by the agent.

Other HTTP errors (including authentication failures), redirects and invalid acknowledgements stop
the agent. Redirects are never followed with the bearer token. Fix the URL/token before restarting.
A successful send requires HTTP 202 and `{"accepted": true}`; a generic HTML success page is rejected.

The agent emits one JSON line per attempt: `delivered`, `retry_scheduled`, `backoff`,
`collection_error`, `no_cpu_delta` or `fatal`. Delivery lines include `discarded_samples`,
`retry_in` (seconds) and a sanitized `error` category. Counts reset after a successful delivery.
Tokens, response bodies and raw network exceptions are excluded from these runtime logs.
Exit codes: 0 for a completed bounded run with at least one acknowledged send, 1 for a fatal
transport failure or a bounded run with no acknowledgements, 2 for invalid arguments, 130 for
keyboard interruption. A 0 exit does not mean every measurement was delivered.

## Fault lab

- Heat: forces a simulated node's temperature to 88°C; alert threshold is 80°C.
- Link pause: stops simulated telemetry. The node becomes offline after 12 seconds without a sample.
- Normal: resumes synthetic samples and normal modeled temperature.
- Export snapshot: downloads the current device data with its measured/simulated mode and timestamps.

Real agents are read-only: no remote shell, reboot command, configuration upload or fault control.
Liveness uses server receive-time, not a device's potentially incorrect wall clock. CPU/memory >=90%
marks a nonthermal node busy. Each device retains at most 120 samples; intended for small labs.

### Automated fault drill

```bash
python -m edgepulse.drill --output fault-drill.json
```

The drill starts its own loopback server on an available port and uses a temporary SQLite
database. It runs the built-in Raspberry Pi simulator through baseline, overheating, cooldown,
link loss, and recovery. Each fault must open an incident. Each recovery must produce a fresh
telemetry sample and resolve the incident from the preceding fault.

A normal run takes about 30 seconds. The report labels the telemetry as simulated and
records each completed stage, its observed wait time, sample receipt time, and incident ID
when applicable. Wait times include the simulator and incident worker polling intervals.
The drill exits 0 on success or 1 with partial stage results and an error on failure.
Omit `--output` to print the report to stdout. The file option requires a new path.

## Docker

```bash
docker compose up --build
```

The published port binds to host loopback. The container runs as a non-root user, retains SQLite in
a named volume, uses no host /proc mount and never receives the Docker socket. Docker was unavailable in the authoring environment. The [first GitHub Actions run](https://github.com/Davorin51/edgepulse/actions/runs/41489569383) subsequently passed on Python 3.11 and 3.12, including Docker image build, Compose startup and the service readiness check. See the KV260 results above for a separate physical-board test.

## Architecture

```mermaid
flowchart TD
    A[Read-only Linux agent] -->|Token-authenticated HTTP| B[FastAPI ingestion]
    C[Python simulator] --> B
    B --> D[SQLite bounded history]
    D --> E[Fleet API and alert state]
    E --> F[Dashboard and JSON export]
    F -->|Demo-only controls| C
```

The static hosted demo uses a separate browser simulation with the same alert thresholds. It is
not a hosted Python backend. The source archive includes both the Python system and static UI.

## Real-device validation (v0.3)

Use the read-only observation tool and the step-by-step protocol in
[docs/real-device-validation.md](docs/real-device-validation.md). It records baseline,
agent interruption/offline, and reconnection/recovery as separate JSON evidence files.
See the [physical KV260 results](examples/kv260-validation/) for the completed run. CI does not reproduce physical-board measurements.

## FPGA benchmark validation (KV260)

Turn the UART log from the linked bare-metal CIFAR-10 accelerator into a structured
correctness and latency report. Optionally compare it with a baseline and fail on a
service-latency regression. This is an offline host-side tool, not another dashboard mode.
See the [KV260 capture and validation guide](docs/fpga-kv260.md).

## Tests

```bash
ruff check .
ruff format --check .
pytest -q --cov=edgepulse
node --check edgepulse/web/app.js
python -m build
```

Tests cover token rejection, malformed metrics, null temperature, status thresholds, reserved IDs,
mode separation, SQLite persistence/retention, scoped fault controls, retry/backoff, fresh-sample
recovery, credential redirect protection, HTTP acknowledgement checks and bounded agent runs.
See docs/verification.md for executed results and remaining limits.

## Scope and next milestones

This is a single-owner lab prototype, not an Internet-facing management service. Dashboard reads can use a separate read token. Configure it and protect access before storing real device telemetry on a shared network.
SQLite device IDs are not a full enrollment/ownership system. The shared token authenticates
write access but is not per-device cryptographic attestation. No OTA update or arbitrary commands.

Next: physical validation on Raspberry Pi and Jetson, device enrollment and per-device scoping,
TLS provisioning, a timestamped ingestion path if lossless buffering is needed, UI automation,
and optional Jetson-specific GPU collectors. The KV260 UART result is a separate offline analysis
of a real bare-metal capture; continuous FPGA telemetry is not validated.
