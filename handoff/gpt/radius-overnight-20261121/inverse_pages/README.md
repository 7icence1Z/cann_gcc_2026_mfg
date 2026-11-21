# One-pass aligned candidate pages plus a bounded dense fallback

CPU implementation, no target compile or timing. Run `python3 -B replay.py` (NumPy); `counts.csv` captures the checked owner results. Inputs and owners match the synthetic half-cell handoff except for the additional disabled-screen cluster control. No private judging data is reconstructed.

Each owner/tile has 32 pages × 64 uint32 relative indices (8 KiB). Point processing is in ascending j; for each cell it appends once to that cell's current page, allocating a new page only when the old one has 64 points. Thus each run is aligned if the arena base is 256-byte aligned; at most one partial page per occupied cell; the total padded lanes equal sum round64(per-cell length). CPU output is checked against the original independent first-K oracle, including exact signed boundaries, tile seam, ignore-self and an integer-bounded translation. Pages only stage candidate IDs, not both coordinate planes; target Gather address semantics and its setup overhead for each nonempty page still need to be tested.

Before committed hits: sample up to 64 uniformly spaced half-key masks per tile. If the mean number of potential occupied live cells exceeds 1, take the original dense tile. This is only a performance heuristic; it cannot remove hits, and no hidden distribution is assumed. If the sample is wrong, pages cannot exceed their hard limit: on overflow, discard uncommitted pages and use the original dense tile with the preceding tile's qct/first-K state still intact. Sample computes only sampled axis-table reads before fallback; admitted tiles pay that sample plus a full build. In a target port it must also avoid precomputing all point keys before this screen.

Results, 40 synthetic owners:
- r6 sparse, all 120 tiles accepted: 35,968 vs 1,474,560 padded query-point lanes (2.44%), largest arena 1792 B. The whole path still pays 235,680 point-key visits across 40 owners, plus bound tests and repeated page work; no cycle or speed claim.
- r100 standard and cluster: each 40/40 tiles routed to dense at the sample, 2,560 sample point visits, no exact box tests or occupied pages.
- Disable sample on dense cluster: all 40 tiles hit the hard 8 KiB limit and fall back correctly; 79,566 box tests across owners were wasted first, proving why a performance screen matters. The sample is not a general workload predictor.
- 1,568 complete ordered queries match the independent oracle and admitted lists match the full geometric certificate. Padding bytes excluded by true page length before first-K selection.

Do not combine with unrelated operator changes to test A2. A later authorized hardware check needs retained outputs and units for per-point A/B lookup and page writes, then compare full end-to-end with a held-out sparse control and dense fallback. This is not a candidate pressure estimator for any hidden test and has no Judge recommendation.
