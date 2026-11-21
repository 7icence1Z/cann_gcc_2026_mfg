# Same-input range-mask budget and dispatch decision

Compare on the exact QBox replay files from fc965d1c using `sig_budget.py`.
It uses 512 queries/owner strip (as in a correctly aligned 40-owner replay),
tile width 2048, K=64, true cumulative hits to model retirement, and qbox's
padded half-width gate. It independently checks every exact hit is contained
in its range mask. Source-level work only. A physical count/phase different
from this model requires redoing the ownership breakdown.

One gain over per-query pack: key the group by the four prefix masks actually
selected, not its Y coordinates. The intersection is identical for every
member. That group shares the bitmap work and materialization but does exact
original query residuals, in original j tile order. It needs per-tile keying
and grouping, and exact query order must not be used to reorder the output.

- Cluster: 4x4 QBox uses 6.19% of dense padded residual lanes and 678
  coordinate packs. Grouped Bitmap8 needs 8.26% and 680 packs, before bitmap
  building. Prefer QBox for this replay.
- Uniform: QBox4 10.93%, 1,280 packs. Grouped Bitmap8 5.81%, 14,170 packs,
  down from 40,960 if ungrouped. That saves about 4.30M padded exact lanes
  against QBox4 but adds 12,890 coordinate packs plus build/group work.
  Break-even allows only roughly 333 baseline lane-cost units per added pack,
  ignoring those other costs. At the local team's *modeled* 0.2255 cyc for
  one dense lane, that is ~75 cycles. A full 2048-lane index pack at their
  *assumed* 5 lane/cyc costs ~410 cycles. Neither number is independently
  measured here: this is a priority gate, not a roofline or performance proof.
  Even the positive branch for small sparse radii can fail because of reuse.
- Keep the 8-bin semantic model; do not queue a full bitmap kernel from these
  counts alone. The most useful missing number is local stable index
  GatherMask latency with correct outputs on the same tile. The relevant
  delta includes elimination of many per-query exact passes, not merely
  counting VT instructions. No need to reconstruct hidden input.

Bitmap cut rule for finite reference/query coordinates and finite positive
r²: for prefix P(t)=(x≤t), drop P(L) only for a lower cut L<q whose separately
rounded axis square is strictly >r²; keep P(H) through the first analogous
upper cut H>q or the full tile. Hence ties retained. For any nested masks
P(L) subset P(H), unsigned bit-difference is also wordwise arithmetic
subtraction, with no borrowing across selected bits; A2 int32 Sub plus
uint16 And form remains unverified for this target. Final gather uses the
original global j and exact v468 residual. Invalid bound/shape → dense.
