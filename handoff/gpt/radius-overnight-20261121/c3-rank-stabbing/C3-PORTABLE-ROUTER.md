# Fixed-memory CPU router

rank_route.hpp is a C++17 fixed-array routing core for the prior Python Cap128. It returns stable ascending uint16 tile-relative candidate lists or explicit dense bits. No output is touched before admission. A whole-tile scalar event budget can abort cleanly, but cannot recover earlier ranking, bounds, or mask setup. Counters start fresh per attempt.

    g++ -std=c++17 -O2 -fno-fast-math -ffp-contract=off -Wall -Wextra -Werror -fsanitize=undefined test_rank_route.cpp -o /tmp/radius-rank-route
    /tmp/radius-rank-route

18,240 exact first-K query comparisons with ascending dense reference; 291 admitted tile attempts and 285 whole-tile fallbacks (deliberate budget caps/nonfinite); 65,536 half-word rank round trips. The Python model still covers complete two-row output. Logical fixed array storage is 8192 B ranks + 512 B masks + 16384 B candidate lists + 128 B counts + 8 B fallback bits = 25224 B, excluding alignment and exact-refine staging. std::ldexp and __builtin_ctzll are CPU scaffolding, not demonstrated target primitives. Next separately price routing/setup, stable coordinate gather and refinement, preserving the burst writer. No CANN build or device timing.
