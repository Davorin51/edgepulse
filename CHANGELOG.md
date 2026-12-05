# Changelog

## 0.3.0

- Serve the dashboard directly from an installed wheel; a source checkout is not needed.
- Package a portable, dependency-free Linux agent for short pilots.
- Provide automated fault drills, local Linux recovery checks, and KV260 UART benchmark comparisons.
- Summarize validation as Markdown and optional JUnit XML, with explicit evidence scope.
- Persist incident history, support optional read authentication and expose device history.
- Ship release assets with SHA-256 checksums. Physical Pi 5 and KV260 integration checks remain separate.

## 0.2.0

- Add configurable exponential retry/backoff for transient Linux-agent transport failures.
- Send fresh samples after recovery; explicitly count discarded samples, without stale replay.
- Reject redirects, invalid acknowledgements, unsafe URL/token configuration and permanent HTTP errors.
- Replace numeric agent status logs with named events and structured delivery fields.
- Bound `--samples` by collection attempts; return a nonzero exit when none are acknowledged.
- Handle unreadable or invalid collected metrics without exposing raw exception details.
- Explicitly close SQLite connections after transactions.
- Add deterministic retry tests and real loopback HTTP failure/recovery and redirect tests.

## 0.1.0

- Initial local telemetry lab, Linux agent, SQLite history, dashboard and simulated fault controls.
