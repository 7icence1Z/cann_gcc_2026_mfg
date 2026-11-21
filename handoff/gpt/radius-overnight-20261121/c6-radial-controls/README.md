# c6: pivot certificate with one exception per original-j block

CPU-only, 4608 queries per arm counting K=7/64, both rows equal. Retains ascending original j, global self skip, first K, and padding. Use a shared pivot distance plane once per owner/tile; a conservative triangle-inequality test rejects points far from that pivot relative to the query plus radius. The simulated oracle and comparison use separate binary32 distances; outward pivot guard is evaluated in binary64 on these tests only. No device arithmetic, reduction API or generic hardware numerical guarantee is claimed.

- Block-min arm drops a 64-j group if its minimum lower-enclosed pivot distance exceeds the query upper cutoff. Sparse shell positives work, but just one interior point per 64 prevents *all* block drops.
- **Top two arm:** also store second-min lower bound and original index of the first. If only the first crosses inside, retain that one index; strict inequalities preserve ties. If all groups admit zero or one exception, store at most eight indices in original order and run the original predicate once. Otherwise fall back before touching output. Unlike a separate scan per leaf, this needs only one padded exact vector stage. No sorting of the actual point stream or index bitmap required. np.argsort models selection only; a proposed top-two device backend must pay real reductions and index extraction.
- Per-lane arm avoids the one-or-two cliff, but must read the full pivot score plane, materialize candidates, and refine them. Logical-source-byte price in the log is a necessary upper budget on permitted scalar refine price under a proportional model, not measured latency; it ignores the second bound pass, resolves no synchronization, and assumes common costs zero.

| Fixture | Simple block min retained | Top-two padded exact work | Point-level candidates |
|---|---:|---:|---:|
| Shell, zero hit | 0% | 0% | 0% |
| One interior per 64 | 100% | 12.5% | 1.56% |
| Just one extra interior point in one of eight groups | 100% | 100% by fallback | 1.76% |
| Two interior per 64 | 100% | 100% | 3.125% |
| D2 uniform | 100% | 100% | 25.5% |
| Offset queries | 100% | 100% | 100% |

The one-extra control is also a falsifier for combining the unresolved group with seven sparse exceptions in one vector launch: 64+7=71 valid lanes, which pad to 128 or 25% of NB512. That alone exceeds the historical 107.554/469 = 22.93% scan-width budget. For one-exception admitted groups, 12.5% leaves only 10.43 percentage points for all setup, writer and waits, before even charging the shared pivot build. Use this as a model screen, not hardware timing or presumed workload coverage.

**Decision:** keep shell, one-interior, one-extra, offset, and near-boundary as paired c6 controls. Top-two fallback is too brittle without representative data, so do not queue it for the rig. Per-lane needs the actual critical owner's candidate fraction and a single real accounting of compare/index handoff + refine; close where the floor already exceeds budget. Do not estimate that from overall hit rate. Run with `python -B compare.py` (NumPy).
