"""Turn a KV260 CIFAR-10 UART capture into a repeatable FPGA benchmark check."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

BANNER = "CIFAR10 KV260 BENCHMARK"
MAX_CAPTURE_BYTES = 2 * 1024 * 1024
UINT = r"([0-9]{1,10})"
TIMER = re.compile(rf"Generic timer: {UINT} Hz")
MEASURE = re.compile(rf"Measuring {UINT} calls; checking every logit\.")
LATENCY = re.compile(rf"(IP observed|Service) us: min={UINT} avg={UINT} max={UINT}")
PASS = re.compile(rf"PASS: warmup/replay and {UINT} measured calls, all logits match\.")


def capture(path: str) -> bytes:
    if path == "-":
        data = sys.stdin.buffer.read(MAX_CAPTURE_BYTES + 1)
    else:
        with Path(path).open("rb") as source:
            data = source.read(MAX_CAPTURE_BYTES + 1)
    if len(data) > MAX_CAPTURE_BYTES:
        raise ValueError("UART capture exceeds 2 MiB; capture only the benchmark session")
    return data


def parse_capture(data: bytes) -> dict:
    """Parse only the last run, never silently keeping an earlier PASS after reboot."""
    lines = [line.strip() for line in data.decode("utf-8", errors="replace").splitlines()]
    result = {
        "schema_version": 1,
        "adapter": "kv260-cifar10-vitis-uart",
        "source": "uart_capture",
        "capture_sha256": hashlib.sha256(data).hexdigest(),
        "status": "incomplete",
        "reason": "benchmark_banner_missing",
        "timer_hz": None,
        "measured_calls": None,
        "all_logits_match": None,
        "ip_observed_us": None,
        "service_us": None,
    }
    start = next((i for i in reversed(range(len(lines))) if lines[i] == BANNER), None)
    if start is None:
        return result

    seen = set()
    terminal = False
    for line in lines[start + 1 :]:
        if line.startswith(("ERROR:", "FAIL ", "TIMEOUT ")):
            kind = line.split(maxsplit=1)[0].rstrip(":").lower()
            result.update(status="failed", reason=f"firmware_{kind}")
            if kind == "fail":
                result["all_logits_match"] = False
            return result
        if match := TIMER.fullmatch(line):
            key, value = "timer_hz", int(match[1])
            valid = 0 < value <= 0xFFFFFFFF
        elif match := MEASURE.fullmatch(line):
            key, value = "measured_calls", int(match[1])
            valid = 0 < value <= 0xFFFFFFFF and "timer_hz" in seen
        elif match := LATENCY.fullmatch(line):
            key = "ip_observed_us" if match[1] == "IP observed" else "service_us"
            lo, avg, hi = map(int, match.groups()[1:])
            value = {"min": lo, "avg": avg, "max": hi}
            valid = 0 <= lo <= avg <= hi <= 0xFFFFFFFF and "measured_calls" in seen
        elif match := PASS.fullmatch(line):
            key, value = "all_logits_match", True
            valid = (
                int(match[1]) == result["measured_calls"]
                and {"ip_observed_us", "service_us"} <= seen
                and all(
                    result["service_us"][stat] >= result["ip_observed_us"][stat]
                    for stat in ("min", "avg", "max")
                )
            )
            terminal = True
        else:
            if line.startswith(
                ("Generic timer:", "Measuring ", "IP observed ", "Service us", "PASS:")
            ):
                result.update(status="invalid", reason="malformed_benchmark_field")
                return result
            continue

        if not valid or key in seen or (terminal and key != "all_logits_match"):
            result.update(status="invalid", reason="inconsistent_benchmark_fields")
            result["all_logits_match"] = None
            return result
        seen.add(key)
        result[key] = value

    if terminal:
        result.update(status="passed", reason=None)
    else:
        result["reason"] = "benchmark_pass_missing"
    return result


def compare(baseline: dict, current: dict, max_regression: float) -> dict:
    """Compare average service time, not IP-only time or camera FPS."""
    summary = {
        "baseline_sha256": baseline["capture_sha256"],
        "metric": "service_us.avg",
        "max_regression_pct": max_regression,
        "baseline_us": (baseline["service_us"] or {}).get("avg"),
        "current_us": (current["service_us"] or {}).get("avg"),
        "change_pct": None,
        "status": "not_comparable",
        "reason": "both_captures_must_pass",
    }
    if baseline["status"] != "passed" or current["status"] != "passed":
        return summary
    if any(baseline[key] != current[key] for key in ("measured_calls", "timer_hz")):
        summary["reason"] = "different_call_count_or_timer"
        return summary
    before, after = summary["baseline_us"], summary["current_us"]
    if not before or not after:
        summary["reason"] = "service_average_below_timer_resolution"
        return summary
    change = 100 * (after - before) / before
    summary.update(
        change_pct=round(change, 6),
        status="regressed" if change > max_regression else "passed",
        reason=None,
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", help="UART log file, or - for stdin")
    parser.add_argument("--baseline", type=Path, help="Optional baseline UART log")
    parser.add_argument("--max-regression-pct", type=float, help="Allowed slowdown vs baseline")
    parser.add_argument("--output", type=Path, help="Save JSON to a new file instead of stdout")
    args = parser.parse_args(argv)
    if args.max_regression_pct is not None and (
        args.baseline is None or not 0 <= args.max_regression_pct <= 100
    ):
        parser.error("--max-regression-pct requires --baseline and a value between 0 and 100")
    try:
        # A baseline is always a file, even if its filename is '-'.
        baseline = parse_capture(capture(str(args.baseline.resolve()))) if args.baseline else None
        result = parse_capture(capture(args.capture))
        if baseline is not None:
            result["comparison"] = compare(baseline, result, args.max_regression_pct or 0.0)
        report = json.dumps(result, indent=2, allow_nan=False) + "\n"
        if args.output is None:
            sys.stdout.write(report)
        else:
            with args.output.open("x", encoding="utf-8") as file:
                file.write(report)
    except (OSError, ValueError) as exc:
        print(f"edgepulse-fpga: {exc}", file=sys.stderr)
        return 2

    comparison_passed = baseline is None or result["comparison"]["status"] == "passed"
    return 0 if result["status"] == "passed" and comparison_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
