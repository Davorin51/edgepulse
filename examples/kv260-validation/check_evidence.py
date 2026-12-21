import csv
import json
from pathlib import Path

p = Path(__file__).resolve().parent
s = json.loads((p / "summary.json").read_text())
q = json.loads((p / "phase-evidence.json").read_text())
with (p / "telemetry.csv").open() as f:
    samples = list(csv.DictReader(f))
assert s["samples"] == len(samples)
assert len(q) == 7 and all(x["passed"] for x in q)
assert q[0]["phase"] == "baseline" and q[0]["state_counts"].get("offline", 0) == 0
t = [float(x["elapsed_s"]) for x in samples]
u = [float(x["uptime_s"]) for x in samples]
assert all(a < b for a, b in zip(t, t[1:], strict=False)) and all(
    a <= b for a, b in zip(u, u[1:], strict=False)
)
assert all(0 <= float(x["cpu_pct"]) <= 100 and 0 <= float(x["memory_pct"]) <= 100 for x in samples)
assert len({x["incident_id"] for x in s["cycles"]}) == 3 and s["same_board_boot"]
for c in s["cycles"]:
    assert c["ethernet_ping_pass"]
    assert (
        c["last_sample_s"]
        < c["incident_opened_s"]
        < c["first_recovery_sample_s"]
        <= c["incident_resolved_s"]
    )
    assert abs(c["detection_s"] - (c["incident_opened_s"] - c["last_sample_s"])) < 0.003
    assert (
        abs(
            c["resolution_after_data_returns_s"]
            - (c["incident_resolved_s"] - c["first_recovery_sample_s"])
        )
        < 0.003
    )
    assert any(abs(v - c["last_sample_s"]) < 0.002 for v in t) and any(
        abs(v - c["first_recovery_sample_s"]) < 0.002 for v in t
    )
    a, b = [f for f in q if f["cycle"] == c["cycle"]]
    assert a["phase"] == "outage" and a["state_counts"].get("offline", 0) > 0
    assert b["phase"] == "recovery" and b["observations"][-1]["state"] != "offline"
print(
    f"Verified capture structure: {len(samples)} samples, {len(s['cycles'])} incident cycles; no hardware rerun."
)
