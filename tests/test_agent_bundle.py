import os
import subprocess
import sys
import zipfile

import pytest

from edgepulse.agent_bundle import build_bundle
from edgepulse.agent_sample import AgentSample
from edgepulse.domain import Sample
from edgepulse.drill import local_lab, request_json


def sample(**changes):
    payload = {
        "device_id": "pi5",
        "name": "Pi test č",
        "platform": "Linux",
        "cpu": 10.1,
        "memory": 5.2,
        "uptime": 30.1,
        "sequence": 0,
    }
    return AgentSample(**(payload | changes))


def test_portable_sample_matches_backend_wire_contract():
    received = Sample.model_validate_json(sample().model_dump_json())
    assert received.mode == "measured"
    assert received.temperature is None
    assert received.name == "Pi test č"


@pytest.mark.parametrize(
    "changes",
    [
        {"device_id": "two words"},
        {"name": ""},
        {"cpu": float("nan")},
        {"memory": 101},
        {"temperature": -41},
        {"uptime": float("inf")},
        {"uptime": 10**400},
        {"sequence": -1},
        {"sequence": True},
    ],
)
def test_invalid_agent_samples_are_rejected(changes):
    with pytest.raises(ValueError):
        sample(**changes)


def test_archive_has_no_dependency_install_and_never_overwrites(tmp_path):
    archive = tmp_path / "edgepulse-agent.pyz"
    build_bundle(archive)
    with zipfile.ZipFile(archive) as zip_file:
        assert {name for name in zip_file.namelist() if not name.endswith("/")} == {
            "__main__.py",
            "edgepulse/__init__.py",
            "edgepulse/agent.py",
            "edgepulse/agent_sample.py",
            "edgepulse/delivery.py",
        }
    with pytest.raises(FileExistsError):
        build_bundle(archive)
    output = subprocess.run(
        [sys.executable, "-IS", str(archive), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    )
    assert "--prompt-token" in output.stdout


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="requires actual Linux /proc")
def test_portable_agent_delivers_measured_sample_without_site_packages(tmp_path):
    archive = tmp_path / "edgepulse-agent.pyz"
    build_bundle(archive)
    token = "local-test-token-at-least-24"
    with local_lab(token=token, demo=False) as client:
        run = subprocess.run(
            [
                sys.executable,
                "-IS",
                str(archive),
                "--url",
                f"http://127.0.0.1:{client.port}",
                "--id",
                "portable-test",
                "--name",
                "Portable agent check",
                "--interval",
                ".5",
                "--samples",
                "4",
            ],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            env={**os.environ, "EDGEPULSE_TOKEN": token},
            timeout=10,
            check=False,
        )
        assert run.returncode == 0, f"{run.stdout}\n{run.stderr}"
        assert token not in run.stdout and token not in run.stderr
        fleet = request_json(client, "GET", "/api/fleet")
        assert {d["device_id"]: d["mode"] for d in fleet["devices"]} == {
            "portable-test": "measured"
        }
