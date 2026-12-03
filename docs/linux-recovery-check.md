# Linux telemetry recovery check

A device that stops sending metrics can look healthy if the dashboard keeps showing
its last sample. This check verifies that EdgePulse opens an offline incident after
telemetry stops, then closes that same incident only after new samples arrive.

It starts a fresh EdgePulse backend on loopback with an isolated SQLite database.
The real Linux agent reads the host's /proc counters and submits samples over HTTP.
The check stops and restarts only the agent process it created. Simulator devices
are disabled for the whole run.

## Run it

On Linux with Python 3.11 or newer, from a checkout:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
python -m edgepulse.linux_check --output linux-recovery.json
```

The check normally takes about 20 seconds. Omit `--output` to print the JSON.
A report path must be new. The exit code is 0 for pass, 1 for a failed check and
2 for invalid usage or output errors. The same check runs in GitHub Actions.

## What counts as a pass?

| Stage | Required evidence |
| --- | --- |
| Baseline | At least two measured samples with increasing sequence numbers and receipt times |
| Outage | Device goes offline and the incident tracker opens an offline incident |
| Recovery | The same incident resolves and at least two measured samples arrive after the previous run's last receipt time |

See the [sample JSON report](examples/linux-recovery.json) from a local Linux run.
Its wait times are observations of the software, including polling intervals.
They are not performance targets or hardware benchmark numbers.

This test uses one Linux host and loopback. It does not test a board, physical
network disruption, power cycling or real-time performance. To run on a separate
Linux target, use the [real-device validation protocol](real-device-validation.md).
For a client pilot, start with a single regression scenario and agree on the
stimulus, the expected result and the evidence to keep.
