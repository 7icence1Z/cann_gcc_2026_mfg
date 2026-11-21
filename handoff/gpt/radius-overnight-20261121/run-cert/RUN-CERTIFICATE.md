# Radius: certified contiguous output runs

**Decision: not a general candidate.** A dense full output, a short first-K stop, or a high match fraction does not imply it works. Only reopen if representative exact fixtures give enough *consecutive original-j* runs certified inside, and the device timing gate below passes. No Judge or DevLab queue entry.

## Mechanism and proof

- Single-batch, finite input and positive normal FP32 r² for the certificate. At the start of each point tile, describe the first 128 original j by up to four contiguous 32-point boxes, once per owner/tile and only if ≥16 active queries. No query grouping, spatial sorting, index, bitmap, new input contract, or host access to input data.
- A query tests boxes in original j order. For each axis, bounded rounded deltas imply that the square of every member's rounded delta is ≤ the larger squared endpoint delta. Adding these upper terms in the same order with the same FP32 round/FTZ mode preserves the inequality. Accept an entire run only if that upper sum ≤ r². Keep the same global self-removal, K cutoff, and two-row padding.
- Stop certifying on the first uncertain run. Run the exact original FP32 predicate on the remainder of the original 128-point prefix, in one pass, then the same exact suffix if not full. Thus no later certified hit can leapfrog an earlier uncertain match, and no successful run needs any select-index reads. An unresolved prefix does not start one vector instruction chain per 32 points. An actually invalid query/box never goes through certificate.
- This is different from the research pack's B2, which asks whether a full, large, original j block is entirely *outside*. It is also different from v386 / cached prefix: those compute exact distances and compact indices even for all hits. This algorithm must beat the stronger 128-point **exact** prefix, not just a 2048-point dense scan. Per-cell reuse and query-side AABB have different layout and ordering.

## CPU output and workload

```sh
g++ -O2 -fno-fast-math -ffp-contract=off -std=c++17 -Wall -Wextra -Werror -fsanitize=undefined run_certificate.cpp -o /tmp/radius_run_cert
/tmp/radius_run_cert > counts.csv
```

360 fixtures, 39,360 queries per arm; dense, exact prefix, and certified prefix all match an independent scalar oracle on both full rows. Includes D2/D3, K=1/7/32/33/64/129, non-finite, 1-ULP boundary, partial tile, second tile, same point multiset reordered, and a 96.875%-matching adversary (31 of each 32 contiguous points for every query). The synthetic cases are not hidden-test reconstructions. Example D3/K64/Q256, padded exact lanes:

| Fixture | Exact 128-prefix + exact suffix | Certified + exact | Certified retires | Interpretation |
|---|---:|---:|---:|---|
| Cluster occurs first | 32,768 | 0 | 256/256 | Avoids 256 exact vector stages; still pays 576 box tests, 744 build comparisons, original output |
| Same points shuffled | 524,288 | 524,288 | 0/256 | Added work; even total hit set is unchanged |
| One outlier per 32 | 32,768 | 32,768 | 0/256 | Near-universal hits and early retirement do **not** support the new mechanism |
| Homogeneous broad radius | 32,768 | 32,768 | 0/256 | Tight early K is insufficient even without planted outliers |
| First tile cold, second dense | 557,056 | 524,288 | 256/256 | At most 5.9% exact lanes saved, before scalar and unchanged work |

The stage/width counters are not timings. A final 32-wide exact segment still charges 64-width arithmetic; suffix and index clipping remain part of a real implementation. Stable range integration with v431 must pass byte-index stride/global j, S/V fence, partial-tile read padding, alignment, no per-run DMA, and both original output rows. Device min/max reduction and scalar box/burst writer behavior have not been implemented or measured. Scalar build is 4×31×2D comparisons (744 in D3), plus loads/finiteness, once per tile, not per query. No benefit is credited to unchanged staging or actual output stores.

## Single go/no-go

On authorized representative inputs, compare this CPU algorithm with the exact-prefix arm using the same actual query owners and original j grouping. If exact-stage savings are absent, close at zero device cost. If enough representative runs pass, first measure stand-alone original exact prefix versus certified prefix on the same controlled dense-ordered and permuted pair, identical output bytes, same staging, with baseline output time and build cost included. No test just against old dense. Let F = unchanged time, A = exact prefix cost before certificate, B = added build + tests + range handling, S = actual time removed from exact work; a 2× prefix-path win needs S ≥ (F+A)/2+B. If F≥A, even perfect retirement cannot give 2× once B>0. If the shuffled arm is materially penalized, no generic dispatch, and no Judge shot. No new Ascend API claimed.
