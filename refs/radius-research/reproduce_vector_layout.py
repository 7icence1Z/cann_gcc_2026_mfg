"""Run the existing vector kernels against two WholeReduceMax value layouts.

Run from any directory: python refs/radius-research/reproduce_vector_layout.py
Requires g++ and the repository's existing build/vec_shim.h.
"""

import contextlib
import importlib.util
import io
import os
from pathlib import Path
import re
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
SIMULATOR = ROOT / "tools/radius_hostsim_vec.py"
OLD_WRITE = "dst.p[(uint32_t)r * (uint32_t)dstRepStride * 8u] = (T)m;"
VALUE_WRITE = OLD_WRITE.replace("* 8u]", "* 2u]")


def run(tag, documented_layout):
    spec = importlib.util.spec_from_file_location("radius_hostsim_vec", SIMULATOR)
    simulator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(simulator)
    if documented_layout:
        # The kernels read even offsets, so the index lane is irrelevant to this test.
        assert simulator.PRELUDE.count(OLD_WRITE) == 1
        simulator.PRELUDE = simulator.PRELUDE.replace(OLD_WRITE, VALUE_WRITE)

    kernel = ROOT / "ops/radius" / tag / "op_kernel/radius.cpp"
    sys.argv = [str(SIMULATOR), "--seg", "--policy", "suffix", "--kernel", str(kernel)]
    output = io.StringIO()
    with tempfile.TemporaryDirectory(prefix="radius-vector-layout-") as workdir:
        simulator.BUILD = workdir
        with contextlib.redirect_stdout(output):
            rc = simulator.main()

    summary = re.search(r"(\d+) 用例, (\d+) 处不一致", output.getvalue())
    if summary is None:
        raise RuntimeError(output.getvalue())
    print(tag, "CANN 9 value layout" if documented_layout else "repository shim", summary[0])
    assert (rc, int(summary[1]), int(summary[2])) == (
        (1, 645, 164) if documented_layout else (0, 645, 0)
    )


if __name__ == "__main__":
    os.environ["RADIUS_BXMODE"] = "1"
    for variant in ("v117b-vec-suffix", "v133-vecsync"):
        run(variant, documented_layout=False)
        run(variant, documented_layout=True)
