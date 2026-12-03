import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from edgepulse.fpga import compare, parse_capture
from edgepulse.release_report import MAX_BYTES, main, summarize_fpga, summarize_stages

FIXTURE = Path(__file__).parent / "fixtures" / "kv260-uart-synthetic.txt"


def linux_report():
    return {
        "schema": 1,
        "mode": "measured",
        "check": "local_linux_agent_recovery",
        "passed": True,
        "stages": [{"stage": name} for name in ("baseline", "outage", "recovery")],
        "server_url": "https://private-url.example",
    }


def write_json(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_cli_mixed_scopes_and_regression(tmp_path):
    raw = FIXTURE.read_bytes()
    baseline = parse_capture(raw)
    current = parse_capture(
        raw.replace(b"min=1180 avg=1200 max=1220", b"min=1300 avg=1320 max=1340")
    )
    current["comparison"] = compare(baseline, current, 5)
    drill = {
        "schema": 1,
        "mode": "simulated",
        "passed": True,
        "stages": [
            {"stage": s} for s in ("baseline", "overheat", "cooldown", "link_loss", "recovery")
        ],
    }
    xml = tmp_path / "out.xml"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "edgepulse.release_report",
            "--linux",
            write_json(tmp_path / "linux.json", linux_report()),
            "--drill",
            write_json(tmp_path / "drill.json", drill),
            "--fpga-fixture",
            write_json(tmp_path / "fpga.json", current),
            "--junit",
            str(xml),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1, proc.stderr
    assert "Result: FAIL" in proc.stdout
    assert "Simulated · fault drill" in proc.stdout
    assert "Synthetic · UART fixture" in proc.stdout
    assert "+10.00%" in proc.stdout
    assert "private-url" not in proc.stdout
    assert "private-url" not in xml.read_text()
    suite = ET.parse(xml).getroot()
    assert suite.attrib["tests"] == "3"
    assert suite.attrib["failures"] == "1"
    assert len(suite.findall("./testcase/failure")) == 1


def test_passing_subset_is_clearly_limited(tmp_path, capsys):
    assert main(["--linux", write_json(tmp_path / "linux.json", linux_report())]) == 0
    text = capsys.readouterr().out
    assert "Result: PASS" in text
    assert "Omitted checks were not evaluated" in text
    assert "KV260" not in text


def test_rejects_mislabeled_or_incomplete_passing_report():
    data = linux_report()
    with pytest.raises(ValueError):
        summarize_stages({**data, "mode": "simulated"}, linux=True)
    incomplete = {**data, "stages": data["stages"][:1]}
    with pytest.raises(ValueError):
        summarize_stages(incomplete, linux=True)
    assert summarize_stages({**incomplete, "passed": False}, linux=True).status == "FAIL"


@pytest.mark.parametrize("invalid", [b"{}", b"{broken", b"[]", b"x" * (MAX_BYTES + 1)])
def test_bad_input_never_creates_artifact(tmp_path, invalid):
    report = tmp_path / "input.json"
    xml = tmp_path / "report.xml"
    report.write_bytes(invalid)
    with pytest.raises(SystemExit) as exc:
        main(["--linux", str(report), "--junit", str(xml)])
    assert exc.value.code == 2
    assert not xml.exists()


def test_never_overwrites_existing_junit(tmp_path):
    xml = tmp_path / "existing.xml"
    xml.write_text("original")
    with pytest.raises(SystemExit) as exc:
        main(["--linux", write_json(tmp_path / "linux.json", linux_report()), "--junit", str(xml)])
    assert exc.value.code == 2
    assert xml.read_text() == "original"


def test_uart_scope_never_attests_hardware():
    parsed = parse_capture(FIXTURE.read_bytes())
    normal = summarize_fpga(parsed, fixture=False)
    assert normal.passed and "unverified" in normal.scope
    bad_baseline = {"status": "not_comparable", "change_pct": None}
    assert not summarize_fpga({**parsed, "comparison": bad_baseline}, fixture=False).passed
