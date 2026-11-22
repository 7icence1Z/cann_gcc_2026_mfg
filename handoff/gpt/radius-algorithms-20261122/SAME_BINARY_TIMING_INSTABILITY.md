# Timing and declaration correction

Date: 2026-11-22
Branch: dot/radius-algorithms-20261122

## Correction to the earlier note

The two screenshots originally treated as same-code repeats were **not** the same host declaration:
- v597-bd20all hard-coded `cap = 20`;
- v598-bd20mix used the mixed cap branches, leaving c4/c5/c6 at the default path.

The device kernel bytes were the same, but the host-side blockDim declaration differed. Therefore the earlier claim that the screenshot pair alone proves aggregate timing contamination is retracted.

The real same-declaration comparison reported by the overnight branch is v598 versus v600:
- c4: 1331.606 vs 2620.065 us
- c5: 928.271 vs 1777.475 us
- c6: 423.568 vs 814.989 us
- c1: 21.497 vs 9.850 us

This instead supports the question: actual executed width is not uniquely determined by the host declaration, or another platform/container state is affecting execution. The v598/v600 pair must be analyzed before attributing the effect to queue noise.

## Correct next diagnostic

Keep the following separate:
1. **Declaration effect:** v597 versus v598, where host caps differ.
2. **Same-declaration reproducibility:** v598 versus v600, with the same host declaration.
3. **Empty-kernel floor:** the overnight branch's multi-process sweep found a floor around 6.3 us with no reliable block-count slope, so the earlier 0.121 us/block model is retired.

For (2), collect raw per-repetition samples and record actual runtime block/route information if available. Keep OUTBIN/canary checks. Do not call the result "same-binary timing instability" until the host declaration and effective execution width are both controlled.
