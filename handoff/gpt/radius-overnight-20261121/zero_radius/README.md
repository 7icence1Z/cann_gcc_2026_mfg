# v501 zero-radius preparation bypass
Standalone variant, pinned kernel blob `147880f1feb4d3c161d941279cbca2f816b72702`. Run `python3 -B zero.py radius.cpp candidate.cpp`; expected candidate blob `63f765cf8191456240b6e25617199cd371b0b1ea`.

In the existing GridScan arm only, skip the table build, query staging and count init when both original `r` and `r2` are zero; skip their two now-idle full barriers. The original scan loop already ran zero times for these values. Output still uses the original owner-clipped sink, chunking, padding, DMA transfers and handshakes; live count becomes the constant zero. Tiny positive radii whose square underflows, all other radii, and all other dispatch paths keep their work. No new API or CPU work; retain existing host ABI and device-only execution.

Stock 29/29; independent directed test with true zero, binary32-underflowing positive radius and ordinary positive radii across D2/D3 and FP32/FP16 verified both full output rows (24 comparisons) and guard branch traces. `python3 -B check.py /path/to/04_sandbox radius.cpp`.

No CANN build, NPU or judge run. This proves skipped source operations only; file-layout spillover and end-to-end savings are unmeasured. No evidence a scored case uses zero radius. Do not spend a Judge slot to find out.
