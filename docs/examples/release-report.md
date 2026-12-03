# EdgePulse validation report

**Result: FAIL** (supplied checks only)

| Check | Evidence scope | Result | Summary |
| --- | --- | --- | --- |
| Linux telemetry recovery | Measured · local Linux agent, loopback only | PASS | 3/3 stages completed |
| Fault and alert lifecycle | Simulated · fault drill | PASS | 5/5 stages completed |
| KV260 benchmark | Synthetic · UART fixture | FAIL | Benchmark passed; service latency +10.00% vs baseline (regressed) |

Omitted checks were not evaluated. This report does not certify hardware.
