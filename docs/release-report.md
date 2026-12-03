# Release validation report

Combine saved EdgePulse check results into one short Markdown report for a reviewer.
Optionally export JUnit XML for a CI test-report viewer. Each supplied check gets a
pass/fail verdict and an evidence label: measured local Linux, simulation, synthetic
UART fixture or UART capture of unverified origin.

## Run it

From a checkout with `pip install -e .`:

```bash
python -m edgepulse.linux_check --output linux.json
python -m edgepulse.drill --output drill.json
edgepulse-fpga tests/fixtures/kv260-uart-synthetic.txt --output fpga.json

edgepulse-report --linux linux.json --drill drill.json \
  --fpga-fixture fpga.json --junit release-junit.xml > release-report.md
```

For a real UART capture pass its report with `--fpga` instead. To add a latency gate,
supply a baseline and the allowed slowdown when generating that JSON. See the
[KV260 guide](fpga-kv260.md) for what makes benchmark runs comparable.

Run the summary step even if a preceding check fails if you want to collect partial
results. A valid failed or incomplete check is shown in the report. An unreadable or
malformed required input is an error. For release gates, explicitly pass every
required input path, so a missing file cannot silently become an omitted check.
The output path for JUnit must be new.

| Exit code | Meaning |
| --- | --- |
| 0 | All supplied checks passed |
| 1 | At least one supplied check did not pass; review the report |
| 2 | Invalid arguments, unsupported report, or I/O error |

## Example

[View a sample review report](examples/release-report.md). The deliberate **FAIL**
is a 10% service-latency regression against a 5% threshold in synthetic UART
data. The Linux result is from a real local run; the alert drill used simulation.

The summary trusts supported EdgePulse check verdicts and validates their shape.
It does not rerun tests, attest provenance or certify hardware. Raw logs, paths,
URLs, IDs and error messages from the input reports are not included. Retain the
source artifacts separately when traceability is required.
