"""Verify a measured Linux agent's disconnect and recovery in an isolated local lab."""

import argparse
import http.client
import json
import os
import secrets
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from edgepulse.drill import POLL_INTERVAL, STAGE_TIMEOUT, DrillError, local_lab, request_json

DEVICE = "linux-recovery-check"
ONLINE = {"healthy", "busy", "hot"}


@contextmanager
def local_agent(client, token):
    # Only the subprocess started here is ever stopped. No target host is accepted.
    command = [
        sys.executable,
        "-m",
        "edgepulse.agent",
        "--url",
        f"http://127.0.0.1:{client.port}",
        "--id",
        DEVICE,
        "--name",
        "Local recovery check",
        "--interval",
        "1",
    ]
    with subprocess.Popen(
        command,
        env={**os.environ, "EDGEPULSE_TOKEN": token},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as agent:
        try:
            yield agent
        finally:
            if agent.poll() is None:
                agent.terminate()
                try:
                    agent.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    agent.kill()
                    agent.wait(timeout=3)


def has_fresh_samples(history, after):
    """Require two distinct, increasing samples received strictly after the cutoff."""
    samples = [item for item in history if item["mode"] == "measured" and item["received"] > after]
    return any(
        current["received"] > previous["received"] and current["sequence"] > previous["sequence"]
        for previous, current in zip(samples, samples[1:], strict=False)
    )


def wait_for(client, stage, *, after=0.0, incident_id=None, agent=None):
    started = time.monotonic()
    deadline = started + STAGE_TIMEOUT
    while time.monotonic() < deadline:
        if agent is not None and agent.poll() is not None:
            raise DrillError(f"{stage}: local agent exited before the check passed")
        fleet = request_json(client, "GET", "/api/fleet")
        device = next((d for d in fleet["devices"] if d["device_id"] == DEVICE), None)
        if device and device["mode"] == "measured":
            offline = stage == "outage"
            ready = (
                device["state"] == "offline"
                if offline
                else device["state"] in ONLINE and has_fresh_samples(device["history"], after)
            )
            if ready:
                event = None
                if stage != "baseline":
                    status = "open" if offline else "resolved"
                    response = request_json(client, "GET", f"/api/incidents?status={status}")
                    event = next(
                        (
                            row
                            for row in response["incidents"]
                            if row["device_id"] == DEVICE
                            and row["kind"] == "offline"
                            and row["status"] == status
                            and (incident_id is None or row["id"] == incident_id)
                            and (
                                offline
                                or any(
                                    tick["mode"] == "measured"
                                    and after < tick["received"] <= row["resolved"]
                                    for tick in device["history"]
                                )
                            )
                        ),
                        None,
                    )
                if stage == "baseline" or event is not None:
                    return {
                        "stage": stage,
                        "state": "offline" if offline else "online",
                        "wait_s": round(time.monotonic() - started, 3),
                        "fresh_samples_confirmed": not offline,
                        "incident_id": event["id"] if event else None,
                        "incident_status": event["status"] if event else None,
                    }, device["last_seen"]
        time.sleep(min(POLL_INTERVAL, max(0, deadline - time.monotonic())))
    raise DrillError(f"{stage}: expected state or incident not observed")


def run_check():
    report = {
        "schema": 1,
        "check": "local_linux_agent_recovery",
        "mode": "measured",
        "scope": "local Linux host and deliberate agent-process stop; no external board",
        "passed": False,
        "stages": [],
    }
    stages = report["stages"]
    token = secrets.token_urlsafe(32)
    try:
        with local_lab(token=token, demo=False) as client:
            with local_agent(client, token) as agent:
                baseline, _ = wait_for(client, "baseline", agent=agent)
                stages.append(baseline)
            outage, cutoff = wait_for(client, "outage")
            stages.append(outage)
            with local_agent(client, token) as agent:
                recovery, _ = wait_for(
                    client, "recovery", after=cutoff, incident_id=outage["incident_id"], agent=agent
                )
                stages.append(recovery)
    except DrillError as exc:
        report["error"] = str(exc)
    except (OSError, ValueError, TypeError, KeyError, http.client.HTTPException) as exc:
        report["error"] = f"Local agent or API error ({type(exc).__name__})"
    else:
        report["passed"] = True
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write JSON to a new file instead of stdout")
    args = parser.parse_args(argv)
    if not sys.platform.startswith("linux") or not Path("/proc/stat").is_file():
        parser.error("this check requires Linux /proc")
    if args.output is None:
        report = run_check()
        print(json.dumps(report, indent=2))
    else:
        try:
            with args.output.open("x", encoding="utf-8") as target:
                report = run_check()
                json.dump(report, target, indent=2)
                target.write("\n")
        except OSError as exc:
            parser.exit(2, f"{parser.prog}: {exc}\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
