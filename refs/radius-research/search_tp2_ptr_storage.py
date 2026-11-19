"""Search for output differences caused by padding after the logical batch ptr vectors."""

from collections import Counter

from search_tp2_host_chain import HOST_SETUP, PACKAGE, entry, fixtures, ref, run


TARGET = entry.ROOT / "ops/radius/v300-logical-ptr-length"
BLOCKS = (0, 1, 3, 40)


def padded_cases():
    for d in (2, 3):
        for fp16 in (0, 1):
            for bx, by in ((1, 1), (2, 2), (3, 3), (3, 2), (2, 3)):
                px, py = [0, *range(2, 2 * bx, 2), 12], [0, *range(1, by), 6]
                clustered_x = [(q // 2 * 4,) * d for q in range(12)]
                clustered_y = [(q * 4,) * d for q in range(6)]
                case = ref.case("packed_ptr", d, 3, 1, False, px, py, clustered_x,
                                clustered_y, fp16=fp16)
                for axis in ("x", "y", "both"):
                    for pad_x, pad_y in (([0], [0]), ([0, 0, 0], [0, 0, 0]), ([0] * 8, [0] * 8),
                                         ([0] * (-len(px) % 8), [0] * (-len(py) % 8)),
                                         ([12, 12, 12], [6, 6, 6])):
                        physical = dict(case)
                        if axis != "y":
                            physical["px"] = px + pad_x
                        if axis != "x":
                            physical["py"] = py + pad_y
                        yield axis, case, physical


def main():
    for name in ("radius.cpp", "radius_tiling.h", "tiling_key_radius.h"):
        relative = "op_kernel/" + name
        assert (PACKAGE / relative).read_bytes() == (TARGET / relative).read_bytes(), name

    regular = list(fixtures())
    injected = list(padded_cases())
    logical = regular + [case for _, case, _ in injected]
    physical = regular + [case for _, _, case in injected]
    origins = ", ".join(f'{{{len(c["px"])}, {len(c["py"])}}}' for c in logical)
    inject = f"""
    static const int originLengths[][2] = {{{origins}}};
    ctx.inputs[2].origin.dims = {{originLengths[c.id][0]}};
    ctx.inputs[3].origin.dims = {{originLengths[c.id][1]}};
"""
    setup = (HOST_SETUP[:HOST_SETUP.index("    // Controlled fault injections")]
             + inject + HOST_SETUP[HOST_SETUP.index("    if (optiling::TilingFunc"):])
    stub = entry.STUB.replace(
        "    Shape shape;\n    const Shape &GetStorageShape()",
        "    Shape shape;\n    Shape origin;\n"
        "    const Shape &GetOriginShape() const { return origin; }\n"
        "    const Shape &GetStorageShape()",
    )
    old, old_meta, old_rejected = run(physical, len(physical), host_setup=setup, host_stub=stub)
    new, new_meta, new_rejected = run(physical, len(physical), package=TARGET,
                                      host_setup=setup, host_stub=stub)
    assert not old_rejected and not new_rejected
    assert old.keys() == new.keys() == {(i, bn) for i in range(len(logical)) for bn in BLOCKS}
    assert old_meta[:len(regular)] == new_meta[:len(regular)]
    assert all(old[i, bn] == new[i, bn] for i in range(len(regular)) for bn in BLOCKS)
    failures = Counter()
    first = None
    for i, (axis, case, storage) in enumerate(injected, len(regular)):
        expected = ref.oracle(case).tolist()
        assert old_meta[i][5:7] == (len(storage["px"]) - 1, len(storage["py"]) - 1)
        assert new_meta[i][5:7] == (len(case["px"]) - 1, len(case["py"]) - 1)
        for bn in BLOCKS:
            got, baseline = new[i, bn], old[i, bn]
            assert got["out"] == expected and not got["CAN"] and not got["UNW"], (i, bn, got, expected)
            assert not baseline["CAN"] and not baseline["UNW"], (i, bn)
            if baseline["out"] != expected:
                failures[axis] += 1
                first = first or (case["px"], case["py"], storage["px"], storage["py"],
                                  baseline["out"], expected)
    assert failures and failures["y"]
    print(f"{len(regular) * len(BLOCKS)} unpadded executions unchanged")
    print(f"{len(injected) * len(BLOCKS)} padded executions match reference after fix")
    print(f"Old failures by padded input: {dict(failures)}")
    print(f"First mismatch (logical px/py, storage px/py, old output, reference): {first}")


if __name__ == "__main__":
    main()
