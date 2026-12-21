# FPGA validation: KV260 / CIFAR-10 INT8

EdgePulse can check the UART output of the
[KV260 CIFAR-10 benchmark firmware](https://github.com/Davorin51/kv260-cifar10-int8-fpga-inference/blob/main/Vitis/cifar10_app/src/main.c).
This is a separate, offline validation path for the bare-metal firmware. It is not the
Linux telemetry agent, does not require the EdgePulse server, and does not program the board.

## Capture and report

1. Connect the KV260 carrier's J4 USB-to-UART/JTAG port to your lab machine. See
   [AMD's KV260 interfaces guide](https://docs.amd.com/r/en-US/ug1089-kv260-starter-kit/Interfaces).
   Open the UART console selected by your application/BSP (typically 115200 baud,
   8N1, no flow control). Enable raw session logging before launching the benchmark.
2. Run the linked firmware with its matching bitstream. Save plain UART text from
   `CIFAR10 KV260 BENCHMARK` through the final result. Do not copy prompts or recent
   sample values from the EdgePulse dashboard. If a capture includes multiple banners,
   only the most recent attempt is evaluated, even if it is incomplete.
3. On the host, convert the capture to a JSON report:

   ```bash
   pip install -e .
   edgepulse-fpga current.uart.log --output current.json
   ```

A completed run requires the expected timer and run count, internally consistent latency
statistics and the firmware's final all-logits-match verdict. Partial data, malformed fields,
firmware errors, timeouts and logit mismatches do not pass. Input is capped at 2 MiB.
Use `-` as the input filename to pipe a completed capture; without `--output` JSON goes
to stdout. An output file must not already exist. The report hashes the capture but
does not embed raw UART lines.

## Check for a latency regression

```bash
edgepulse-fpga current.uart.log --baseline baseline.uart.log \
  --max-regression-pct 5 --output comparison.json
```

The check fails if average firmware service time is more than 5% slower; exactly 5%
passes. The default margin is 0%. Both captures must pass and have the same generic
timer frequency and measured call count. **Also verify manually** that hardware,
clocks, workload, test vectors and measurement scope match. Matching metadata alone
does not prove comparability. Record firmware commits, bitstreams and board setup with
the captures. Use repeated runs to establish a sensible tolerance for your lab.

- **IP observed:** PS start-register write to detected done; includes MMIO and polling.
- **Service:** buffers, cache maintenance, setup, start/poll and invalidation. It is
  not full camera or model preprocessing latency and is not extrapolated to camera FPS.
- **Exit codes:** 0 = success, 1 = benchmark or comparison did not pass, 2 = invalid
  arguments or I/O error. Capture SHA-256 identifies input bytes; it does not attest
  that an actual board produced them or independently verify the reported logits.

## Try without hardware

```bash
python -m edgepulse.fpga tests/fixtures/kv260-uart-synthetic.txt
```

This fixture is fabricated to match the firmware's text format; none of its values
are FPGA results. The parser runs off-target. See the [archived physical UART capture replay](../examples/kv260-validation/uart-replay-checks.json)
for a separate bench example, including a deliberately truncated capture and a synthetic latency regression.
Capture your own reference run before using a latency threshold on a changed setup.
