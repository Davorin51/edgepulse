"""Standard-library telemetry payload used by the portable Linux agent."""

import json
import math
import re
from dataclasses import asdict, dataclass, field

DEVICE_ID = r"^[a-zA-Z0-9_-]{1,48}$"


def in_range(value, minimum, maximum):
    try:
        return type(value) in (float, int) and minimum <= value <= maximum and math.isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True)
class AgentSample:
    device_id: str
    name: str
    platform: str
    cpu: float
    memory: float
    uptime: float
    sequence: int
    temperature: float | None = None
    mode: str = field(default="measured", init=False)

    def __post_init__(self):
        if not isinstance(self.device_id, str) or not re.fullmatch(DEVICE_ID, self.device_id):
            raise ValueError("Invalid device ID")
        if not all(
            isinstance(text, str) and 1 <= len(text) <= 64 for text in (self.name, self.platform)
        ):
            raise ValueError("Device name and platform must contain 1 to 64 characters")
        if not all(in_range(value, 0, 100) for value in (self.cpu, self.memory)):
            raise ValueError("CPU and memory must be between 0 and 100")
        if self.temperature is not None and not in_range(self.temperature, -40, 150):
            raise ValueError("Temperature out of range")
        if (
            not in_range(self.uptime, 0, math.inf)
            or type(self.sequence) is not int
            or self.sequence < 0
        ):
            raise ValueError("Invalid uptime or sequence")

    def model_dump_json(self) -> str:
        # Compatible with the backend wire format. The backend still validates every request.
        return json.dumps(asdict(self), allow_nan=False, separators=(",", ":"))
