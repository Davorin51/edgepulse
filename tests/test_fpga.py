import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from edgepulse.fpga import MAX_CAPTURE_BYTES, compare, main, parse_capture

FIXTURE = Path(__file__).parent / "fixtures" / "kv260-uart-synthetic.txt"
LOG = FIXTURE.read_bytes()


def test_pass_with_crlf_and_boot_noise():
    raw = b"Some boot noise\r\n" + LOG.replace(b"\n", b"\r\n")
    result = parse_capture(raw)
    assert result["status"] == "passed"
    assert result["all_logits_match"] is True
    assert result["capture_sha256"] == hashlib.sha256(raw).hexdigest()
    assert result["timer_hz"] == 100_000_000
    assert result["measured_calls"] == 20
    assert result["ip_observed_us"]["avg"] == 1000
    assert result["service_us"]["avg"] == 1200


@pytest.mark.parametrize(
    ("data", "status", "reason"),
    [
        (b"nothing", "incomplete", "benchmark_banner_missing"),
        (LOG.split(b"PASS:")[0], "incomplete", "benchmark_pass_missing"),
        (LOG + b"CIFAR10 KV260 BENCHMARK\n", "incomplete", "benchmark_pass_missing"),
        (LOG.replace(b"20 measured", b"21 measured"), "invalid", "inconsistent_benchmark_fields"),
        (LOG.replace(b"max=1220", b"max=1199"), "invalid", "inconsistent_benchmark_fields"),
        (LOG.replace(b"avg=1200", b"avg=abc"), "invalid", "malformed_benchmark_field"),
        (LOG.replace(b"100000000 Hz", b"0 Hz"), "invalid", "inconsistent_benchmark_fields"),
        (
            LOG.replace(b"Service us: min=1180", b"Service us: min=980"),
            "invalid",
            "inconsistent_benchmark_fields",
        ),
        (
            LOG.replace(b"Generic timer:", b"Generic timer: 1 Hz\nGeneric timer:"),
            "invalid",
            "inconsistent_benchmark_fields",
        ),
        (
            LOG.split(b"IP observed")[0] + b"FAIL sample=0 class=1 expected=2 actual=3",
            "failed",
            "firmware_fail",
        ),
        (LOG.split(b"IP observed")[0] + b"TIMEOUT sample=0", "failed", "firmware_timeout"),
        (LOG.split(b"Generic timer:")[0] + b"ERROR: not idle", "failed", "firmware_error"),
    ],
)
def test_incomplete_or_failed_run_is_not_a_pass(data, status, reason):
    result = parse_capture(data)
    assert (result["status"], result["reason"]) == (status, reason)
    assert result["all_logits_match"] is (False if reason == "firmware_fail" else None)


def test_comparison_threshold_uses_service_latency():
    before = parse_capture(LOG)
    after = parse_capture(LOG.replace(b"min=1180 avg=1200 max=1220", b"min=1300 avg=1320 max=1340"))
    assert compare(before, after, 10)["status"] == "passed"
    regression = compare(before, after, 9.99)
    assert regression["status"] == "regressed"
    assert regression["change_pct"] == 10


def test_incompatible_and_failed_runs_do_not_compare():
    before = parse_capture(LOG)
    other_timer = parse_capture(LOG.replace(b"100000000 Hz", b"200000000 Hz"))
    assert compare(before, other_timer, 10)["reason"] == "different_call_count_or_timer"
    assert compare(before, parse_capture(b""), 10)["reason"] == "both_captures_must_pass"


def test_cli_runs_from_stdin_and_writes_only_new_output(tmp_path):
    output = tmp_path / "report.json"
    proc = subprocess.run(
        [sys.executable, "-m", "edgepulse.fpga", "-", "--output", str(output)],
        input=LOG,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(output.read_text())["status"] == "passed"
    assert main([str(FIXTURE), "--output", str(output)]) == 2
    assert json.loads(output.read_text())["status"] == "passed"


def test_cli_exit_reports_regression(tmp_path, capsys):
    current = tmp_path / "current.log"
    current.write_bytes(LOG.replace(b"min=1180 avg=1200 max=1220", b"min=1300 avg=1320 max=1340"))
    assert main([str(current), "--baseline", str(FIXTURE), "--max-regression-pct", "5"]) == 1
    assert json.loads(capsys.readouterr().out)["comparison"]["status"] == "regressed"


def test_cli_rejects_oversize_capture(tmp_path, capsys):
    path = tmp_path / "oversize.log"
    path.write_bytes(b"x" * (MAX_CAPTURE_BYTES + 1))
    assert main([str(path)]) == 2
    assert "exceeds" in capsys.readouterr().err
