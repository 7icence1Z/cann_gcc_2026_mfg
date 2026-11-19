"""Verify v299 with the actual host callback, kernel, and independently sized output."""

from search_tp2_host_chain import HOST_SETUP, PACKAGE, entry, fixtures, ref, run


TARGET = entry.ROOT / "ops/radius/v299-output-k-fallback"

INJECTIONS = r"""
    if (c.id == META_FIRST || c.id >= META_FIRST + 2) { attrs.hasK = false; }
    if (c.id == META_FIRST + 1 || c.id == META_FIRST + 2 || c.id == META_FIRST + 7) {
        ++ctx.out.shape.dims[1];
    }
    if (c.id == META_FIRST + 3) { ctx.out.shape.dims.clear(); }
    if (c.id == META_FIRST + 5) { ctx.out.shape.dims[1] = 4000004; }
"""


def main():
    for path in ("op_kernel/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (TARGET / path).read_bytes() == (PACKAGE / path).read_bytes(), path

    regular = list(fixtures())
    n = len(regular)
    control = ref.case("independent_width", 2, 3, 1, False, [0, 6, 12], [0, 2, 4],
                       [(0, 0)] * 12, [(0, 0)] * 4)
    single = dict(control, px=[0, 12], py=[0, 4])
    single_default = ref.case("single_default", 2, 32, 1, False, [0, 39], [0, 75],
                              [(0, 0)] * 39, [(0, 0)] * 75)
    cases = regular + [control] * 4 + [dict(control, K=0), control]
    cases += [single, single, single_default, dict(single_default, fp16=1)]
    setup = (HOST_SETUP[:HOST_SETUP.index("    // Controlled fault injections")]
             + INJECTIONS + HOST_SETUP[HOST_SETUP.index("    if (optiling::TilingFunc"):])
    # Only launch injected cases when the resolved width matches the actual buffer.
    setup = setup.replace("if (c.id >= META_FIRST) { return; }",
                          "if (c.id >= META_FIRST && (td.k != c.K || c.id == META_FIRST + 1)) { return; }")
    old, old_meta, old_rejected = run(cases, n, host_setup=setup)
    new, new_meta, new_rejected = run(cases, n, package=TARGET, host_setup=setup)

    normal = {(i, blocks) for i in range(n) for blocks in (0, 1, 3, 40)}
    preserved = {(i, blocks) for i in (n + 8, n + 9) for blocks in (0, 1, 3, 40)}
    assert old.keys() == normal | preserved
    assert all(old[key] == new[key] for key in old)
    assert old_meta[:n] == new_meta[:n]
    assert not old_rejected and new_rejected == [n + 2, n + 5]
    assert [row[4] for row in old_meta[n:n + 6]] == [32, 3, 32, 32, 32, 32]
    assert {row[0] - n: row[4] for row in new_meta[n:n + 4]} == {0: 3, 1: 3, 3: 32, 4: 0}
    assert old_meta[n + 6:] == new_meta[n + 4:]
    assert len(new_meta[n + 4:]) == 4 and all(row[4] == 32 for row in new_meta[n + 4:])

    recovered = {(i, blocks) for i in (n, n + 4) for blocks in (0, 1, 3, 40)}
    assert new.keys() == normal | preserved | recovered
    for i, blocks in preserved | recovered:
        result = new[i, blocks]
        assert result["out"] == ref.oracle(cases[i]).tolist()
        assert not result["CAN"] and not result["UNW"]

    print(f"{len(normal)} normal executions unchanged; {len(recovered)} recovered executions match reference")
    print(f"{len(preserved)} single-batch executions with missing K preserve K=32 and match reference")
    print("Single-batch nondefault and malformed output descriptions leave baseline tiling unchanged")
    print("Missing K: independent [2,12] -> K=3 (old K=32); [2,0] -> K=0")
    print("Explicit K retained; unavailable shape uses default; invalid concrete widths rejected")


if __name__ == "__main__":
    main()
