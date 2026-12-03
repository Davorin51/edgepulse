"""Summarize EdgePulse checks as Markdown and optional JUnit XML."""

import argparse
import json
import math
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class Check:
    name: str
    scope: str
    status: str
    evidence: str = ""

    @property
    def passed(self) -> bool:
        return self.status == "PASS"


def load_report(path: Path) -> dict:
    with path.open("rb") as file:
        raw = file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("report exceeds 2 MiB")
    try:
        report = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError("report is not valid JSON") from exc
    if not isinstance(report, dict):
        raise ValueError("expected a JSON object")
    return report


def schema_is_v1(data, key):
    version = data.get(key)
    return type(version) is int and version == 1


def summarize_stages(data, *, linux: bool) -> Check:
    mode = "measured" if linux else "simulated"
    expected = (
        ("baseline", "outage", "recovery")
        if linux
        else ("baseline", "overheat", "cooldown", "link_loss", "recovery")
    )
    if (
        not schema_is_v1(data, "schema")
        or data.get("mode") != mode
        or (linux and data.get("check") != "local_linux_agent_recovery")
        or type(data.get("passed")) is not bool
        or not isinstance(data.get("stages"), list)
    ):
        raise ValueError("not a supported Linux recovery or simulator report")
    stages = data["stages"]
    names = tuple(stage.get("stage") if isinstance(stage, dict) else None for stage in stages)
    if names != expected[: len(names)] or (data["passed"] and names != expected):
        raise ValueError("stage list does not match the stated check result")
    scope = "Measured · local Linux agent, loopback only" if linux else "Simulated · fault drill"
    name = "Linux telemetry recovery" if linux else "Fault and alert lifecycle"
    evidence = f"{len(names)}/{len(expected)} stages completed"
    return Check(name, scope, "PASS" if data["passed"] else "FAIL", evidence)


def summarize_fpga(data, *, fixture: bool) -> Check:
    if (
        not schema_is_v1(data, "schema_version")
        or data.get("adapter") != "kv260-cifar10-vitis-uart"
        or data.get("source") != "uart_capture"
    ):
        raise ValueError("not a supported KV260 UART report")
    status = data.get("status")
    if status not in ("passed", "failed", "incomplete", "invalid"):
        raise ValueError("unrecognized KV260 check status")
    evidence = "Benchmark " + status
    comparison = data.get("comparison")
    comparison_ok = True
    if "comparison" in data:
        if not isinstance(comparison, dict) or comparison.get("status") not in (
            "passed",
            "regressed",
            "not_comparable",
        ):
            raise ValueError("unrecognized KV260 comparison status")
        comparison_ok = comparison["status"] == "passed"
        change = comparison.get("change_pct")
        if comparison["status"] == "not_comparable":
            evidence += "; baseline not comparable"
        elif type(change) in (int, float) and abs(change) <= 1e15 and math.isfinite(change):
            evidence += f"; service latency {change:+.2f}% vs baseline ({comparison['status']})"
        else:
            raise ValueError("comparison is missing a finite latency change")
    scope = "Synthetic · UART fixture" if fixture else "UART capture · hardware source unverified"
    return Check(
        "KV260 benchmark",
        scope,
        "PASS" if status == "passed" and comparison_ok else "FAIL",
        evidence,
    )


def markdown(checks: list[Check]) -> str:
    passed = all(check.passed for check in checks)
    rows = [
        "# EdgePulse validation report",
        "",
        f"**Result: {'PASS' if passed else 'FAIL'}** (supplied checks only)",
        "",
        "| Check | Evidence scope | Result | Summary |",
        "| --- | --- | --- | --- |",
    ]
    rows.extend(f"| {c.name} | {c.scope} | {c.status} | {c.evidence} |" for c in checks)
    rows.extend(
        ["", "Omitted checks were not evaluated. This report does not certify hardware.", ""]
    )
    return "\n".join(rows)


def junit(checks: list[Check]) -> str:
    suite = ET.Element(
        "testsuite",
        name="EdgePulse validation",
        tests=str(len(checks)),
        failures=str(sum(not check.passed for check in checks)),
    )
    for check in checks:
        case = ET.SubElement(suite, "testcase", classname="edgepulse.validation", name=check.name)
        ET.SubElement(case, "system-out").text = f"{check.scope}: {check.evidence}"
        if not check.passed:
            ET.SubElement(case, "failure", message=check.evidence)
    ET.indent(suite)
    return ET.tostring(suite, encoding="unicode", xml_declaration=True) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--linux", type=Path, help="Local Linux recovery JSON")
    parser.add_argument("--drill", type=Path, help="Simulated fault drill JSON")
    fpga = parser.add_mutually_exclusive_group()
    fpga.add_argument("--fpga", type=Path, help="UART benchmark JSON")
    fpga.add_argument("--fpga-fixture", type=Path, help="UART benchmark JSON from synthetic data")
    parser.add_argument("--junit", type=Path, help="Also write XML to a new file")
    args = parser.parse_args(argv)
    if not any((args.linux, args.drill, args.fpga, args.fpga_fixture)):
        parser.error("supply at least one check report")
    try:
        checks = []
        if args.linux:
            checks.append(summarize_stages(load_report(args.linux), linux=True))
        if args.drill:
            checks.append(summarize_stages(load_report(args.drill), linux=False))
        if args.fpga or args.fpga_fixture:
            path = args.fpga or args.fpga_fixture
            checks.append(summarize_fpga(load_report(path), fixture=args.fpga_fixture is not None))
        if args.junit:
            with args.junit.open("x", encoding="utf-8") as file:
                file.write(junit(checks))
        sys.stdout.write(markdown(checks))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")
    return 0 if all(check.passed for check in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
