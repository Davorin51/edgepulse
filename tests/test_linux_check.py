import json
import sys

import pytest

from edgepulse import linux_check


def sample(received, sequence, mode="measured"):
    return {"received": received, "sequence": sequence, "mode": mode}


@pytest.mark.parametrize(
    ("samples", "expected"),
    [
        ([sample(10, 5), sample(11, 0), sample(12, 1)], True),
        ([sample(10, 5), sample(11, 6)], False),
        ([sample(11, 5), sample(12, 5)], False),
        ([sample(11, 5), sample(11, 6)], False),
        ([sample(11, 0), sample(12, 1, "simulated")], False),
    ],
)
def test_requires_two_fresh_measured_samples_from_restarted_agent(samples, expected):
    assert linux_check.has_fresh_samples(samples, after=10) is expected


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux check CLI")
def test_reports_failure_and_does_not_replace_existing_report(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(linux_check, "run_check", lambda: {"passed": False, "stages": []})
    assert linux_check.main([]) == 1
    assert json.loads(capsys.readouterr().out)["passed"] is False
    output = tmp_path / "report.json"
    assert linux_check.main(["--output", str(output)]) == 1
    with pytest.raises(SystemExit) as exc:
        linux_check.main(["--output", str(output)])
    assert exc.value.code == 2
    assert json.loads(output.read_text())["passed"] is False
