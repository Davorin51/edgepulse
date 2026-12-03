# Portable Linux agent

For a short pilot on an existing Linux device, copy one file and run it. The
portable agent uses the same collectors, HTTP transport and retry logic as the
regular agent. It needs Python 3.11+ and Linux /proc, but does not install
dependencies on the target. It does not add a service, change the network,
require root, or install an operating system.

## Build and hand off

On your machine, from the EdgePulse checkout:

```bash
python3 -m edgepulse.agent_bundle --output edgepulse-agent.pyz
```

This command uses only Python's standard library. The output path must be new.
Copy `edgepulse-agent.pyz` onto the target using an approved method. Share the
ingestion token separately through your agreed secret-sharing channel. Start the
EdgePulse backend on an address the target can reach and keep it on a trusted
lab network or behind HTTPS. Do not expose a plaintext lab endpoint to the Internet.

## Run on the device

```bash
python3 edgepulse-agent.pyz --url https://YOUR_APPROVED_ENDPOINT \
  --id pi5 --name 'Raspberry Pi 5' --platform 'Raspberry Pi 5' --prompt-token
```

Enter the ingestion token when prompted; input is hidden. For non-interactive use,
omit `--prompt-token` and provide `EDGEPULSE_TOKEN` through the process environment.
Use Ctrl+C to stop the foreground process. Removing the file removes the portable
agent. Copy a new reviewed artifact when you need to update it.

The repository tests the portable agent with site-packages disabled, including
measured Linux telemetry sent to a temporary localhost backend. A physical Pi
run and a customer-specific network setup are separate verification steps.

## Pilot with no software deployed

If the goal is to automate the verdict from an existing test, start with a small
set of redacted captures from the customer's own lab rather than deploying an
agent. Agree on the expected outcome and deliver a repeatable check plus the
[summary report](release-report.md). A live agent is useful when continuous
telemetry or recovery detection is part of the pilot.
